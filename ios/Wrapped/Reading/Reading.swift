import SwiftUI
import UserNotifications

/// Reads the messages of the year with the help of a shortcut, because iOS has no other way for an app to see them. The shortcut is a
/// simple loop: it asks here what to look for, looks, and hands over what it found. Everything that needs a decision is decided here, so
/// the shortcut never has to change, and it can stop at any time without a loss.
@MainActor
@Observable
final class Reading {
    static let shared = Reading()

    enum Phase: Equatable {
        case idle
        /// The shortcut was started, and iOS asks whether it may.
        case asking
        case reading
        /// Nothing came for a while. What is there stays.
        case stopped
        /// Everything is there, and the story can be made of it.
        case complete
        case failed(Problem)
    }

    enum Problem: Equatable {
        case oldShortcut, notStarted, notSaved
        /// It ran to its end, and there was no message, or none that counts.
        case nothing
    }

    private(set) var phase = Phase.idle
    /// How many messages came so far.
    private(set) var count = 0
    /// Everything after this is there.
    private(set) var reached: Date?
    /// How much of the time is read, from 0 to 1.
    private(set) var share = 0.0
    private(set) var secondsLeft: Double?
    /// Changes with everything the shortcut does.
    private(set) var signs = 0
    /// Your texts have no name, and in a group nobody can tell them from those of strangers.
    private(set) var needsYourCard = false
    /// Whether to say so when it is ready.
    private(set) var tells = false

    @ObservationIgnored private var plan: ReadingPlan?
    @ObservationIgnored private let folder: URL
    @ObservationIgnored private let tally: Tally
    @ObservationIgnored private let zone: TimeZone
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private var rests = 0
    /// Since when the shortcut should have begun.
    @ObservationIgnored private var waitsSince: Date?
    /// Counts the starts of the shortcut, wherever they came from.
    private(set) var starts = 0
    /// When how much was still to do.
    @ObservationIgnored private var pace: [(at: Date, left: Double)] = []

    init(folder: URL = .applicationSupportDirectory.appending(path: "Reading"), vocabulary: Vocabulary? = .standard,
         zone: TimeZone = .current, now: @escaping () -> Date = { .now }) {
        (self.folder, self.zone, self.now) = (folder, zone, now)
        tally = Tally(folder: folder, vocabulary: vocabulary)
        plan = ReadingPlan.load(folder)
        guard plan != nil else { return }
        (phase, tells) = (.stopped, plan!.tells)
        Task {
            await update()
            if phase == .stopped, await tally.missing(in: plan?.span ?? 0..<0).isEmpty { phase = .complete }
        }
    }

    /// For tests and pictures: stands still.
    init(_ phase: Phase, count: Int = 0, reached: Date? = nil, secondsLeft: Double? = nil) {
        (folder, zone, now) = (.temporaryDirectory.appending(path: "no-reading"), .current, { .now })
        tally = Tally(folder: folder, vocabulary: nil)
        (self.phase, self.count, self.reached, self.secondsLeft) = (phase, count, reached, secondsLeft)
        share = reached == nil ? 0 : 0.5
    }

    /// Whether there is something to go on with.
    var isUnderWay: Bool { plan != nil }
    /// The one that is read, also when somebody goes on with it in the next one.
    var year: Int { (plan ?? ReadingPlan()).year }

    // MARK: The steps of the shortcut

    /// Returns the number of this run. Every other step names it: when the shortcut runs twice, the older one ends.
    func begin(version: String) async -> String {
        (waitsSince, starts) = (nil, starts + 1)
        guard version == Shortcut.version else {
            phase = .failed(.oldShortcut)
            // Not empty, or iOS would ask the person for it
            return "none"
        }
        Shortcut.isAdded = true
        let fresh = ReadingPlan(now: now(), zone: zone)
        var plan = plan ?? fresh
        plan.begin(fresh)
        keep(plan)
        pace = []
        await update()
        guard self.plan?.run == plan.run else { return "none" }
        phase = count == 0 ? .asking : .reading
        signs += 1
        return "\(plan.run)"
    }

    enum Next: String { case read, whole, one, rest, done }

    func next(run: String) async -> Next {
        guard var plan, run == "\(plan.run)" else { return .done }
        signs += 1
        // Reading for a long time makes a phone warm
        if ProcessInfo.processInfo.thermalState.rawValue >= ProcessInfo.ThermalState.serious.rawValue, rests < 15 {
            rests += 1
            return .rest
        }
        rests = 0
        let missing = await tally.missing(in: plan.span)
        // Somebody may have deleted or started everything again during every "await"
        guard self.plan?.run == plan.run else { return .done }
        guard plan.next(missing) != nil else {
            await finish()
            return .done
        }
        keep(plan)
        return Next(rawValue: plan.way.rawValue)!
    }

    /// What to look for: a little more than needed, because "after 9:00" leaves out what came at 9:00. The shortest stretch needs all that a
    /// search can find for itself.
    var asked: Range<Date> {
        let span = plan?.asked ?? 0..<1, more = plan?.canBeShorter == false ? 1.0 : 60
        return Date(timeIntervalSince1970: Double(span.lowerBound) / 1000 - 60)..<Date(timeIntervalSince1970: Double(span.upperBound) / 1000 + more)
    }

    func take(_ handover: Handover, run: String) async {
        guard var plan, run == "\(plan.run)", let asked = plan.asked else { return }
        do {
            // When nothing can be read even one by one, trying again would not help
            let content = await Task.detached { handover.content }.value ?? (plan.way == .oneByOne ? .init() : nil)
            guard self.plan?.run == plan.run else { return }
            // As many as it may find at once: there may be more
            let part = handover.count < ReadingPlan.most ? asked : content?.complete(in: asked) ?? (plan.canBeShorter ? nil : asked)
            if let content, let span = part {
                try await tally.take(Stretch(span: span, messages: content.messages))
                plan.isThere(span, count: handover.count)
            } else if content == nil {
                plan.didNotFit(count: handover.count)
            } else {
                plan.wasTooMuch()
            }
            guard let now = self.plan else { return await tally.forget() }
            guard now.run == plan.run else { return }
            keep(plan)
            // Not the time in which iOS asked its questions
            if phase != .reading { pace = [] }
            await update()
            guard self.plan?.run == plan.run else { return }
            phase = count == 0 ? .asking : .reading
            await tellIfItStops()
        } catch {
            plan.run += 1
            keep(plan)
            phase = .failed(.notSaved)
        }
        signs += 1
    }

    private func finish() async {
        await update()
        guard plan != nil else { return }
        phase = .complete
        await tell("Your Wrapped is ready", "\(count.formatted()) messages, counted. Tap to play it.")
    }

    /// iOS tells nobody that a shortcut stopped, and by then the app may have ended. So this is always five minutes ahead: what comes in puts it
    /// off, and "ready" takes its place.
    private func tellIfItStops() async {
        await tell("Your Wrapped stopped on the way", "Everything up to here is safe. Tap to go on.", after: 300)
    }

    /// For somebody who has left the app and wants to know. iOS shows nothing while the app is in front.
    private func tell(_ title: String, _ body: String, after seconds: TimeInterval? = nil) async {
        #if os(iOS)
        guard tells else { return }
        let note = UNMutableNotificationContent()
        (note.title, note.body, note.sound) = (title, body, .default)
        let trigger = seconds.map { UNTimeIntervalNotificationTrigger(timeInterval: $0, repeats: false) }
        try? await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "reading", content: note, trigger: trigger))
        #endif
    }

    private func tellsNothingMore() {
        guard tells else { return }
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: ["reading"])
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: ["reading"])
    }

    private func keep(_ plan: ReadingPlan) {
        var plan = plan
        plan.tells = tells
        self.plan = plan
        try? plan.save(folder)
    }

    private func update() async {
        guard let span = plan?.span else { return }
        let missing = await tally.missing(in: span), left = missing.reduce(0) { $0 + Double($1.upperBound - $1.lowerBound) }
        (count, needsYourCard) = (await tally.count, await tally.mistakesOthersForYou)
        reached = missing.first.map { Date(timeIntervalSince1970: Double($0.upperBound) / 1000) }
        share = 1 - left / Double(span.upperBound - span.lowerBound)
        pace.append((.now, left))
        // The last few minutes say best how fast it goes
        if pace.count > 12 { pace.removeFirst() }
        let seconds = Date.now.timeIntervalSince(pace[0].at), done = pace[0].left - left
        secondsLeft = pace.count > 3 && done > 0 && seconds > 10 ? left / done * seconds : nil
    }

    // MARK: For the screens

    /// The person taps "Start" or "Go on". The rest happens in `begin`.
    func isStarted() {
        waitsSince = .now
        phase = count == 0 ? .asking : .reading
    }

    /// The app is in front again. When the shortcut has not begun by then, iOS could not find it, or somebody said no.
    func isBack() {
        // Whoever is here sees it on the screen
        tellsNothingMore()
        guard let since = waitsSince, Date.now.timeIntervalSince(since) > 1 else { return }
        Task {
            // It may be the shortcut that brings the app back
            try? await Task.sleep(for: .seconds(1.5))
            if waitsSince != nil { hasNotStarted() }
        }
    }

    /// iOS says that the shortcut failed.
    func hasFailed() { if waitsSince == nil { isQuiet() } else { hasNotStarted() } }

    private func hasNotStarted() {
        waitsSince = nil
        phase = .failed(.notStarted)
    }

    /// On the way to Apple's page. Then it starts from the beginning, with what is there already.
    func isAddedAgain() {
        waitsSince = nil
        if phase != .complete { phase = .idle }
    }

    /// Nothing came for a while: iOS stopped the shortcut, or somebody did.
    func isQuiet() { if phase == .asking || phase == .reading { phase = .stopped } }

    /// Enough for a story while the rest is still coming: the last 30 days.
    var canPlayAlready: Bool { count > 0 && share < 1 && (reached.map { $0.timeIntervalSinceNow < -30 * 86_400 } ?? false) }

    /// What is there so far, as a story. nil when there is not enough for one.
    func story() async throws -> Data? {
        guard let plan else { return nil }
        guard let story = try await tally.story(year: plan.year, zone: zone, now: now()) else { return nil }
        return try StoryJSON.encode(story)
    }

    /// Forgets that it looked, so that it looks again the next time.
    func hasNothing() async {
        await forget()
        phase = .failed(.nothing)
    }

    func isNotSaved() { phase = .failed(.notSaved) }

    /// Asks whether the app may send a notification, only when somebody wants one. False: it may not, and iOS will not ask again.
    func tellWhenReady() async -> Bool {
        let center = UNUserNotificationCenter.current()
        if await center.notificationSettings().authorizationStatus == .denied { return false }
        tells = (try? await center.requestAuthorization(options: [.alert, .sound])) ?? false
        if let plan { keep(plan) }
        await tellIfItStops()
        return true
    }

    /// The story is safe, or somebody does not want it: everything that was read goes.
    func forget() async {
        tellsNothingMore()
        (plan, tells) = (nil, false)
        await tally.forget()
        #if os(iOS)
        await KeepPart.deleteTraces()
        #endif
        (phase, count, reached, share, secondsLeft, pace) = (.idle, 0, nil, 0, nil, [])
    }
}
