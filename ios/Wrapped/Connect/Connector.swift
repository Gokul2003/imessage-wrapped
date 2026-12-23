import Network
import SwiftUI

/// Finds the Mac, shows its number and brings the story over. The screens only follow `step`.
@MainActor
@Observable
final class Connector {
    enum Step: Equatable {
        case looking
        /// More than one Mac has its door open.
        case choosing([String])
        case number(String, mac: String)
        case arrived
        case failed(Problem)
    }

    enum Problem: Equatable { case localNetworkIsOff, lost, refused, otherVersion, unreadable, notSaved }

    private(set) var step: Step
    /// Nothing for a while: time for advice.
    private(set) var isSlow = false

    @ObservationIgnored private let save: (Data) throws -> Void
    @ObservationIgnored private var browser: NWBrowser?
    @ObservationIgnored private var macs: [String: NWEndpoint] = [:]
    @ObservationIgnored private var tasks: [Task<Void, Never>] = []
    @ObservationIgnored private var talk: Task<Void, Never>?
    /// The Mac at the other end of `talk`.
    @ObservationIgnored private var partner: String?
    @ObservationIgnored private var cameBack = Date.distantPast

    init(step: Step = .looking, save: @escaping (Data) throws -> Void) {
        self.step = step
        self.save = save
    }

    /// Starts from the beginning. The first time, this makes iOS ask for the local network.
    func look() {
        stop()
        (step, isSlow, macs) = (.looking, false, [:])
        let nearby = NWParameters()
        // Also without a common Wi-Fi, or on one that keeps its devices apart: the way AirDrop reaches a Mac
        nearby.includePeerToPeer = true
        let browser = NWBrowser(for: .bonjour(type: Greeting.service, domain: nil), using: nearby)
        browser.stateUpdateHandler = { [weak self] state in MainActor.assumeIsolated { self?.changed(state) } }
        browser.browseResultsChangedHandler = { [weak self] results, _ in MainActor.assumeIsolated { self?.found(results) } }
        browser.start(queue: .main)
        self.browser = browser
        after(15) { $0.isSlow = true }
    }

    func stop() {
        browser?.cancel()
        browser = nil
        tasks.forEach { $0.cancel() }
        tasks = []
        hangUp()
    }

    private func hangUp() {
        talk?.cancel()
        (talk, partner) = (nil, nil)
    }

    /// The app is in front again: after the question about the local network, after Settings, or after a break.
    func resume() {
        cameBack = .now
        if [.looking, .failed(.localNetworkIsOff), .failed(.lost)].contains(step) { look() }
    }

    func choose(_ name: String) {
        guard let endpoint = macs[name] else { return look() }
        hangUp()
        partner = name
        talk = Task { [weak self] in
            let link = MacLink(endpoint)
            await withTaskCancellationHandler {
                await self?.talk(to: name, over: link)
            } onCancel: {
                link.close()
            }
            link.close()
        }
    }

    // MARK: Looking

    private func changed(_ state: NWBrowser.State) {
        switch state {
        case .waiting(.dns(DNSServiceErrorType(kDNSServiceErr_PolicyDenied))):
            // Also true while iOS is still asking. Then the app is not active, and `resume` comes after the answer.
            after(1) {
                guard $0.step == .looking, UIApplication.shared.applicationState == .active else { return }
                $0.step = .failed(.localNetworkIsOff)
            }
        case .failed:
            after(1) { if $0.step == .looking { $0.look() } }
        default:
            break
        }
    }

    private func found(_ results: Set<NWBrowser.Result>) {
        macs = [:]
        for case .service(let name, _, _, _) in results.map(\.endpoint) {
            macs[name] = results.map(\.endpoint).first { if case .service(name, _, _, _) = $0 { true } else { false } }
        }
        switch step {
        case .looking where !macs.isEmpty, .choosing:
            // A second Mac may answer a moment after the first
            after(0.4) { $0.pick() }
        default:
            break
        }
    }

    private func pick() {
        let names = macs.keys.sorted()
        switch (step, names.count) {
        case (.looking, 1):
            // The same Mac is often reported more than once: over the Wi-Fi, over a cable
            if partner != names[0] { choose(names[0]) }
        case (.looking, 2...):
            // The greeting of the first one may still be going on
            hangUp()
            step = .choosing(names)
        case (.choosing, 1...): step = .choosing(names)
        case (.choosing, 0): look()
        default: break
        }
    }

    private func after(_ seconds: Double, _ action: @escaping (Connector) -> Void) {
        tasks.append(Task { [weak self] in
            try? await Task.sleep(for: .seconds(seconds))
            guard !Task.isCancelled, let self else { return }
            action(self)
        })
    }

    // MARK: Talking

    private func talk(to mac: String, over link: MacLink) async {
        do {
            let number = try await Self.within(10) { try await link.greet() }
            try Task.checkCancellation()
            step = .number(number, mac: mac)
            let data = try await link.story()
            try save(data)
            try? await link.confirm()
            step = .arrived
        } catch {
            guard !Task.isCancelled else { return }
            // iOS closes connections while the app is away, and that shows only now: get a new number without a word
            if case MacLink.Problem.lost = error, Date.now.timeIntervalSince(cameBack) < 5 { return look() }
            let problem: Problem = switch error {
            case MacLink.Problem.refused: .refused
            case MacLink.Problem.otherVersion: .otherVersion
            case is Library.Problem: .unreadable
            case is CocoaError: .notSaved
            default: .lost
            }
            step = .failed(problem)
        }
    }

    private static func within<T: Sendable>(_ seconds: Double, _ work: @escaping @Sendable () async throws -> T) async throws -> T {
        try await withThrowingTaskGroup(of: T.self) { group in
            group.addTask { try await work() }
            group.addTask {
                try await Task.sleep(for: .seconds(seconds))
                throw MacLink.Problem.lost
            }
            defer { group.cancelAll() }
            return try await group.next()!
        }
    }
}
