import SwiftUI

/// Moves through the cards: which one shows, how far its time has run, and what holds it up.
///
/// A move changes the state at once and the slide only follows it, so quick taps never wait for an animation.
@MainActor
@Observable
final class StoryPlayer {
    /// What can stop the clock.
    enum Hold: Hashable {
        /// These also freeze the card in the middle of its moves.
        case press, drag, background
        /// These only keep it from moving on by itself.
        case button, sheet, voiceOver, question
    }

    /// A card on the stage. During a move there are two. Every visit is a new layer, so its entrance plays again.
    struct Layer: Identifiable, Equatable {
        let id: Int
        let index: Int
        /// Set when the card leaves: it slides away exactly as it was.
        var frozen: Double?
    }

    let looks: [CardLook]
    /// Nothing moves and no card goes on by itself.
    var isStill: Bool { didSet { if isStill != oldValue { sync() } } }
    private(set) var index: Int
    private(set) var direction = 1
    private(set) var layers: [Layer]
    private(set) var holds: Set<Hold> = []
    /// Time of the bar, and time of the card's own moves.
    private(set) var bar = Stopwatch()
    private(set) var card = Stopwatch()

    /// What was picked on the card that asks. The next card opens with it, until the question is left without an answer.
    private(set) var guess: Guess?

    struct Guess: Equatable {
        var name: String
        var isRight: Bool
    }

    @ObservationIgnored private var alarm: Task<Void, Never>?
    @ObservationIgnored private(set) var movedByItself = Date.distantPast

    init(_ looks: [CardLook], at start: Int = 0, isStill: Bool = false) {
        precondition(!looks.isEmpty)
        self.looks = looks
        self.isStill = isStill
        index = min(max(0, start), looks.count - 1)
        layers = [Layer(id: 0, index: min(max(0, start), looks.count - 1))]
        if looks[index].waits { holds.insert(.question) }
        sync()
    }

    var count: Int { looks.count }
    var isFirst: Bool { index == 0 }
    var isLast: Bool { index == count - 1 }
    var isPaused: Bool { holds.contains(.button) }

    /// How full the bar of the current card is.
    func fill(at now: Date) -> Double {
        // A card that waits, and the last one, have no time to show
        isStill || isLast || holds.contains(.question) ? 1 : min(1, bar.read(at: now) / looks[index].seconds)
    }

    func time(of layer: Layer, at now: Date) -> Double {
        layer.frozen ?? (isStill ? .infinity : card.read(at: now))
    }

    // MARK: Moving

    func canMove(_ step: Int) -> Bool { looks.indices.contains(index + step) }

    /// False: there is no card on that side.
    @discardableResult
    func move(_ step: Int) -> Bool {
        guard canMove(step) else { return false }
        go(to: index + step)
        return true
    }

    func go(to target: Int) {
        guard looks.indices.contains(target) else { return }
        // Not on the way back to the question: the card that slides away then still shows it
        if holds.contains(.question) { guess = nil }
        let now = Date.now
        layers[layers.count - 1].frozen = time(of: layers[layers.count - 1], at: now)
        layers = layers.suffix(1) + [Layer(id: layers[layers.count - 1].id + 1, index: target)]
        direction = target < index ? -1 : 1
        index = target
        holds.subtract([.button, .question])
        if looks[target].waits { holds.insert(.question) }
        bar = Stopwatch()
        card = Stopwatch()
        sync()
    }

    /// The card that slid in now covers the ones below it.
    func settled(_ id: Int) { layers.removeAll { $0.id < id } }

    // MARK: Time

    func hold(_ hold: Hold, _ on: Bool) {
        guard holds.contains(hold) != on else { return }
        if on { holds.insert(hold) } else { holds.remove(hold) }
        sync()
    }

    /// What a waiting card waited for has happened: from now on its time runs.
    func answer(_ guess: Guess? = nil) {
        self.guess = guess
        bar = Stopwatch()
        hold(.question, false)
    }

    private func sync() {
        let now = Date.now
        card.run(!isStill && holds.isDisjoint(with: [.press, .drag, .background]), at: now)
        bar.run(!isStill && !isLast && holds.isEmpty, at: now)
        alarm?.cancel()
        guard bar.isRunning else { return }
        let left = max(0, looks[index].seconds - bar.read(at: now))
        alarm = Task { [weak self] in
            try? await Task.sleep(for: .seconds(left))
            guard !Task.isCancelled, let self else { return }
            movedByItself = .now
            move(1)
        }
    }
}

/// Time that can be stopped and goes on where it was.
struct Stopwatch: Equatable {
    private var spent = 0.0
    private var since: Date?

    var isRunning: Bool { since != nil }

    func read(at now: Date) -> Double {
        spent + (since.map { max(0, now.timeIntervalSince($0)) } ?? 0)
    }

    mutating func run(_ on: Bool, at now: Date) {
        guard on != isRunning else { return }
        spent = read(at: now)
        since = on ? now : nil
    }
}
