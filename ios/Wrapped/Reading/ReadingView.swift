import SwiftUI

/// From "add the shortcut" to the story, on this iPhone alone.
struct ReadingView: View {
    let reading: Reading
    let save: (Data) throws -> Void
    let back: () -> Void
    let done: () -> Void
    /// Before the shortcut runs for the first time.
    @State private var step: Start
    /// Left for Apple's page with the shortcut at this time.
    @State private var left: Date?
    @State private var startsItself = false
    @State private var shows: URL?
    /// The story of what is there so far, played while the rest comes.
    @State private var early: Deck?
    @State private var asksToStop = false
    @State private var hasNone = false
    @State private var isTooEarly = false
    @State private var returns = 0
    /// The shortcut is there already. Then there is nothing to explain.
    private let startsAtOnce: Bool
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.openURL) private var openURL

    enum Start { case add, allow }

    init(_ reading: Reading, step: Start? = nil, save: @escaping (Data) throws -> Void, back: @escaping () -> Void, done: @escaping () -> Void) {
        (self.reading, self.save, self.back, self.done) = (reading, save, back, done)
        startsAtOnce = step == nil && Shortcut.isAdded
        _step = State(initialValue: step ?? (Shortcut.isAdded ? .allow : .add))
    }

    var body: some View {
        ZStack {
            screen.accessibilityHidden(early != nil)
            if let early {
                StoryView(early, tag: "So far") {
                    HeaderButton("Close", icon: "xmark") { withAnimation(.snappy(duration: 0.4)) { self.early = nil } }
                }
                .transition(.move(edge: .bottom))
                // No names in the app switcher
                if scenePhase != .active { Cover() }
            }
        }
        .background(Palette.cobalt)
        .animation(.easeOut(duration: 0.25), value: reading.phase)
        .animation(.easeOut(duration: 0.25), value: step)
        .sensoryFeedback(trigger: reading.phase) { _, phase in
            switch phase {
            case .complete: .success
            case .stopped, .failed: .warning
            default: nil
            }
        }
        // Not only for the questions: iOS is in no hurry to help an app that nobody looks at
        .preference(key: KeepsAwake.self, value: isRunning)
        .sheet(item: $shows) { ShareSheet(file: $0).presentationDetents([.medium, .large]) }
        .confirmationDialog(isRunning ? "Stop reading?" : "Keep what was read?", isPresented: $asksToStop, titleVisibility: .visible) {
            Button(isRunning ? "Leave it running" : "Keep it for later") { back() }
            Button(isRunning ? "Stop and delete what was read" : "Delete what was read", role: .destructive) {
                Task {
                    await reading.forget()
                    back()
                }
            }
        }
        .alert("There is no shortcut in this copy of the app", isPresented: $hasNone) {} message: {
            Text("Whoever built it has to make the shortcut first. ios/README.md says how.")
        }
        .alert("Not enough yet", isPresented: $isTooEarly) {} message: {
            Text("There is not enough for a story so far. The rest is still coming.")
        }
        .onAppear { if startsAtOnce, reading.phase == .idle { start() } }
        .onChange(of: scenePhase) {
            guard scenePhase == .active else { return }
            returns += 1
            // Somebody taps the notification and wants to see all of it
            if reading.phase == .complete { early = nil }
            // Long enough to have added it
            if let left, Date.now.timeIntervalSince(left) > 3 {
                step = .allow
                startsItself = true
            }
            left = nil
        }
        .task(id: [reading.signs, returns]) {
            // Every sign of life starts this again
            try? await Task.sleep(for: .seconds(90))
            if !Task.isCancelled { reading.isQuiet() }
        }
        // Behind a locked screen nothing can be opened or saved
        .task(id: [reading.phase == .complete, early == nil, scenePhase == .active]) {
            if reading.phase == .complete, early == nil, scenePhase == .active { await finish() }
        }
    }

    private var isRunning: Bool { reading.phase == .asking || reading.phase == .reading }

    @ViewBuilder private var screen: some View {
        Group {
            switch reading.phase {
            case .idle where step == .add: AddIt(add: add) { step = .allow }
            case .idle: AllowIt(startsItself: startsItself, start: start) { step = .add }
            case .asking: Asking()
            case .reading: Counting(reading: reading, play: play)
            case .complete: Arrived()
            case .stopped, .failed: Stopped(reading: reading, again: start, add: add)
            }
        }
        .transition(.opacity)
        .overlay(alignment: .topLeading) {
            if reading.phase != .complete {
                HeaderButton("Back", icon: "chevron.left") { if reading.isUnderWay { asksToStop = true } else { back() } }
                    .foregroundStyle(Palette.cream)
                    .padding(.leading, 12)
            }
        }
    }

    private func add() {
        guard Shortcut.link != nil || Shortcut.file != nil else { return hasNone = true }
        reading.isAddedAgain()
        left = .now
        if let link = Shortcut.link { openURL(link) } else { shows = Shortcut.file }
    }

    private func start() {
        startsItself = false
        reading.isStarted()
        openURL(Shortcut.start)
    }

    private func play() {
        Task {
            early = (try? await reading.story()).flatMap { try? Library.open($0) }
            isTooEarly = early == nil
        }
    }

    private func finish() async {
        // The bubble needs a moment to be seen
        async let pause: ()? = try? Task.sleep(for: .seconds(1.1))
        do {
            let story = try await reading.story()
            _ = await pause
            guard !Task.isCancelled else { return }
            guard let story else { return await reading.hasNothing() }
            try save(story)
            await reading.forget()
            done()
        } catch is Library.Problem {
            await reading.hasNothing()
        } catch {
            reading.isNotSaved()
        }
    }
}

extension URL: @retroactive Identifiable {
    public var id: String { absoluteString }
}

/// "Open in Shortcuts", for the file of the shortcut.
private struct ShareSheet: UIViewControllerRepresentable {
    let file: URL
    func makeUIViewController(context: Context) -> UIActivityViewController { UIActivityViewController(activityItems: [file], applicationActivities: nil) }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

// MARK: - Before it starts

/// A picture of what iOS shows next. It looks as if one could tap it, so that does the same as the button below. Large text needs the room for
/// the words.
private struct Preview<Picture: View>: View {
    let action: () -> Void
    @ViewBuilder let picture: () -> Picture
    @Environment(\.space) private var space
    @Environment(\.dynamicTypeSize) private var textSize

    var body: some View {
        if !textSize.isAccessibilitySize {
            Button(action: action, label: picture)
                .buttonStyle(BigButton.Pressed())
                .frame(maxWidth: .infinity)
                .padding(.top, space.unit * 9)
                .accessibilityHidden(true)
        }
    }
}

private struct AddIt: View {
    let add: () -> Void
    let skip: () -> Void

    var body: some View {
        Step { space in
            Poster("Add the\nshortcut", size: Display.size("shortcut", room: space.size.width - 2 * space.margin, most: space.unit * 21)).rises(0)
            Text("No app may look at your messages, but a shortcut may. \(Shortcut.link == nil ? "Choose Shortcuts and tap" : "Tap") “Add Shortcut”, then come back here.")
                .words()
                .padding(.top, space.unit * 6)
                .rises(2)
            Preview(action: add) { ApplePage() }.pops(after: 0.45, from: .bottom)
        } bottom: { _ in
            VStack(spacing: 4) {
                BigButton(title: "Open it", paper: Palette.lime, ink: Palette.ink, action: add)
                SmallButton("I have it already", action: skip)
            }
            .rises(6)
        }
    }

    /// What to tap on Apple's page.
    private struct ApplePage: View {
        @Environment(\.space) private var space

        var body: some View {
            let u = space.unit
            VStack(spacing: u * 4) {
                HStack(spacing: u * 3) {
                    RoundedRectangle(cornerRadius: u * 3, style: .continuous).fill(Palette.coral).frame(width: u * 11, height: u * 11)
                        .overlay { Image(systemName: "bubble.left.and.bubble.right.fill").font(.system(size: u * 5)).foregroundStyle(Palette.cream) }
                    Text(Shortcut.name).font(.system(size: u * 5.4, weight: .bold))
                    Spacer(minLength: 0)
                }
                Label("Add Shortcut", systemImage: "plus")
                    .font(.system(size: u * 4.6, weight: .semibold))
                    .foregroundStyle(.white)
                    .frame(maxWidth: .infinity, minHeight: u * 12)
                    .background(Palette.apple, in: Capsule())
                    .nudges(after: 1.4)
            }
            .padding(u * 5)
            .foregroundStyle(Palette.ink)
            .background(Palette.cream, in: RoundedRectangle(cornerRadius: u * 7, style: .continuous))
            .frame(maxWidth: u * 74)
        }
    }
}

private struct AllowIt: View {
    let startsItself: Bool
    let start: () -> Void
    let add: () -> Void

    var body: some View {
        Step { space in
            Poster("Just keep\nsaying yes", size: Display.size("saying yes", room: space.size.width - 2 * space.margin, most: space.unit * 21)).rises(0)
            Text("iOS asks a few times whether the shortcut may. Tap the last button each time.")
                .words()
                .padding(.top, space.unit * 6)
                .rises(2)
            Preview(action: start) { Question() }.pops(after: 0.45, from: .top)
        } bottom: { _ in
            VStack(spacing: 4) {
                BigButton(title: "Start", paper: Palette.lime, ink: Palette.ink, action: start)
                    .overlay { if startsItself { Fuse(burnt: start) } }
                SmallButton("Add the shortcut again", action: add)
            }
            .rises(6)
        }
    }

    /// What iOS shows.
    private struct Question: View {
        @Environment(\.space) private var space

        var body: some View {
            let u = space.unit
            VStack(spacing: u * 2) {
                Text("Allow “\(Shortcut.name)” to share 150 messages with “Wrapped”?")
                    .font(.system(size: u * 4.4, weight: .semibold))
                    .multilineTextAlignment(.center)
                    .padding(.bottom, u * 2)
                button("Don’t Allow", Palette.ink.opacity(0.1), Palette.ink)
                button("Allow Once", Palette.apple.opacity(0.35), .white)
                button("Always Allow", Palette.apple, .white).nudges(after: 1.4)
            }
            .padding(u * 5)
            .foregroundStyle(Palette.ink)
            .background(Palette.cream, in: RoundedRectangle(cornerRadius: u * 7, style: .continuous))
            .frame(maxWidth: u * 74)
        }

        private func button(_ text: String, _ paper: Color, _ ink: Color) -> some View {
            Text(text)
                .font(.system(size: space.unit * 4.2, weight: .semibold))
                .foregroundStyle(ink)
                .frame(maxWidth: .infinity, minHeight: space.unit * 10)
                .background(paper, in: Capsule())
        }
    }

    /// Runs around the button and then presses it.
    private struct Fuse: View {
        let burnt: () -> Void
        @State private var isLit = false
        @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver

        var body: some View {
            RoundedRectangle(cornerRadius: 29)
                .trim(from: 0, to: isLit ? 1 : 0)
                .stroke(Palette.coral, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                .allowsHitTesting(false)
                .accessibilityHidden(true)
                .task {
                    // Time to read it. With VoiceOver nobody knows how long that takes
                    guard !voiceOver, !Launch.isStill else { return }
                    withAnimation(.linear(duration: 3.5)) { isLit = true }
                    try? await Task.sleep(for: .seconds(3.5))
                    if !Task.isCancelled { burnt() }
                }
        }
    }
}

// MARK: - While it runs

/// The questions of iOS cover the upper part of the screen, so what to do stands at the bottom.
private struct Asking: View {
    var body: some View {
        Step { space in
            Poster("Ready when\nyou are", size: Display.size("Ready when", room: space.size.width - 2 * space.margin, most: space.unit * 19)).rises(0)
        } bottom: { space in
            HStack(alignment: .bottom, spacing: space.unit * 4) {
                TypingDots(size: space.unit * 3.4)
                    .frame(width: space.unit * 24, height: space.unit * 15)
                    .background(Bubble(side: .leading, radius: space.unit * 7, tail: space.unit * 3).fill(Palette.coral))
                Text("Tap “Always Allow” each time iOS asks.")
                    .words(.heavy, 1.1)
                    // The question must not cover it
                    .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
                    .padding(.bottom, space.unit * 2)
            }
            .pops(after: 0.3, from: .bottomLeading)
            .accessibilityElement(children: .combine)
        }
    }
}

/// How far it is: back through the months to New Year.
private struct Counting: View {
    let reading: Reading
    let play: () -> Void
    /// Nothing came for some seconds. After "Allow Once" iOS asks again every time.
    @State private var isWaiting = false
    @Environment(\.openURL) private var openURL

    var body: some View {
        Step { space in
            let room = space.size.width - 2 * space.margin
            // As wide as it will be with one digit more, so it does not jump while it grows
            let size = Display.size(max(reading.count, 1000) * 3, room: room, most: space.unit * 30)
            Text(Say.int(reading.count))
                .font(.system(size: size, weight: .black).monospacedDigit())
                .tracking(Display.tracking * size)
                .lineLimit(1)
                .fixedSize()
                .contentTransition(.numericText(value: Double(reading.count)))
                .animation(.snappy(duration: 0.8), value: reading.count)
            Text("messages so far")
                .words(.heavy, 1.25)
            Months(year: reading.year, reached: reading.reached ?? .now)
                .padding(.top, space.unit * 9)
        } bottom: { space in
            VStack(alignment: .leading, spacing: 14) {
                Text(advice).words()
                if reading.needsYourCard {
                    Text("People in groups whom you have not saved may count as you, because you have no card of your own. Add one under Settings > Apps > Contacts > My Info, then count again.")
                        .words(.medium, 0.85)
                }
                if reading.canPlayAlready {
                    BigButton(title: "Play it so far", paper: Palette.cream, ink: Palette.ink, action: play).transition(.opacity)
                }
                if reading.tells {
                    Text("Your iPhone tells you when it’s ready.").words(.heavy).frame(maxWidth: .infinity, minHeight: 44)
                } else {
                    SmallButton("Tell me when it’s ready") {
                        Task { if await !reading.tellWhenReady(), let settings = URL(string: UIApplication.openNotificationSettingsURLString) { openURL(settings) } }
                    }
                }
            }
            .animation(.easeOut(duration: 0.25), value: reading.canPlayAlready)
        }
        .accessibilityIdentifier("reading")
        .task(id: reading.signs) {
            isWaiting = false
            try? await Task.sleep(for: .seconds(12))
            isWaiting = !Task.isCancelled
        }
    }

    private var advice: String {
        if isWaiting { return "If iOS asks again, tap “Always Allow”." }
        let rest = " Leave this open if you can."
        guard let seconds = reading.secondsLeft else { return "This takes a few minutes." + rest }
        if seconds < 75 { return "Almost done." }
        let minutes = seconds < 600 ? Int((seconds / 60).rounded(.up)) : Int((seconds / 300).rounded(.up)) * 5
        return "About \(minutes) minutes left." + rest
    }
}

/// The months as bubbles. They fill up from the last one to the first.
private struct Months: View {
    let year: Int
    let reached: Date
    @Environment(\.space) private var space

    var body: some View {
        let calendar = Calendar(identifier: .gregorian), now = Date.now
        let u = space.unit
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: u * 2.4), count: 4), spacing: u * 2.4) {
            ForEach(1...12, id: \.self) { month in
                let start = calendar.date(from: DateComponents(year: year, month: month))!, end = calendar.date(from: DateComponents(year: year, month: month + 1))!
                let state: State = reached <= start ? .read : reached < min(end, now) || (reached >= now && start <= now && now < end) ? .now : start > now ? .later : .waiting
                bubble(StoryCounter.months[month - 1], state)
            }
        }
        .animation(.spring(duration: 0.5, bounce: 0.35), value: reached)
        .accessibilityElement()
        .accessibilityLabel("Read back to \(reached.formatted(.dateTime.month(.wide).day()))")
    }

    private enum State { case read, now, waiting, later }

    private func bubble(_ month: String, _ state: State) -> some View {
        let u = space.unit
        return ZStack {
            if state == .now {
                TypingDots(size: u * 1.9)
            } else {
                Text(month).font(.system(size: u * 4.4, weight: .heavy))
            }
        }
        .frame(maxWidth: .infinity, minHeight: u * 11)
        .foregroundStyle(state == .read || state == .now ? Palette.ink : Palette.cream.opacity(state == .later ? 0.25 : 0.7))
        .background(RoundedRectangle(cornerRadius: u * 5.5, style: .continuous)
            .fill(state == .read ? Palette.lime : state == .now ? Palette.coral : Palette.cream.opacity(state == .later ? 0.05 : 0.14)))
        .scaleEffect(state == .now ? 1.06 : 1)
    }
}

// MARK: - When it does not go on

private struct Stopped: View {
    let reading: Reading
    let again: () -> Void
    let add: () -> Void

    var body: some View {
        let words = words
        Step { space in
            let room = space.size.width - 2 * space.margin
            Poster(words.title, size: words.title.split(separator: "\n").map { Display.size(String($0), room: room, most: space.unit * 19) }.min() ?? 60).rises(0)
            Text(words.text).words(.semibold, 1.12).padding(.top, space.unit * 6).rises(1)
        } bottom: { _ in
            VStack(spacing: 4) {
                if words.needsIt {
                    BigButton(title: "Add the shortcut", paper: Palette.lime, ink: Palette.ink, action: add)
                    SmallButton("Try again", action: again)
                } else {
                    BigButton(title: words.button, paper: Palette.lime, ink: Palette.ink, action: again)
                    SmallButton("Add the shortcut again", action: add)
                }
            }
            .rises(2)
        }
        .accessibilityIdentifier("stopped")
    }

    private var words: (title: String, text: String, button: String, needsIt: Bool) {
        let month = reading.reached.map { $0.formatted(.dateTime.month(.wide)) } ?? "between"
        return switch reading.phase {
        case .failed(.oldShortcut): ("Get the\nnew one", "Wrapped needs a newer version of its shortcut. When iOS asks, choose Replace.", "", true)
        case .failed(.notStarted): ("It did not\nstart", "If iOS could not find the shortcut, add it. If it asked whether the shortcut may, try again and say yes.", "", true)
        case .failed(.notSaved): ("Could not\nsave it", "Your iPhone could not save what was read. If it is full, make some room. Then go on where it stopped.", "Go on", false)
        case .failed(.nothing): ("Nothing\nto count", "The shortcut found no conversations of this year. Are your messages on this iPhone? It has to be allowed to see them, too.", "Try again", false)
        case _ where reading.count == 0: ("Nothing\ncame yet", "Start again, and say yes to everything that iOS asks.", "Start again", false)
        default: ("It stopped\nin \(month)", "Everything up to here is safe. It goes on right where it stopped.", "Go on", false)
        }
    }
}
