import Foundation
import SwiftUI
import Testing
@testable import Wrapped

@MainActor
struct PlayerTests {
    private func looks(_ count: Int = 4, seconds: Double = 60, waits: Int? = nil) -> [CardLook] {
        (0..<count).map { CardLook(paper: .white, ink: .black, seconds: seconds, waits: $0 == waits) }
    }

    /// Waits until something is true, for as long as a busy computer may need.
    private func eventually(_ isTrue: () -> Bool) async throws -> Bool {
        for _ in 0..<500 where !isTrue() { try await Task.sleep(for: .milliseconds(20)) }
        return isTrue()
    }

    @Test func movesBothWaysAndStopsAtTheEnds() {
        let player = StoryPlayer(looks())
        #expect(player.isFirst && !player.move(-1) && player.index == 0)
        #expect(player.move(1) && player.move(1) && player.move(1) && player.isLast)
        #expect(!player.move(1) && player.index == 3)
        #expect(player.move(-1) && player.index == 2 && player.direction == -1)
    }

    @Test func quickTapsNeverPileUp() {
        let player = StoryPlayer(looks(20))
        for _ in 0..<10 { player.move(1) }
        #expect(player.index == 10 && player.layers.count == 2)
        #expect(player.layers.first?.frozen != nil && player.layers.last?.frozen == nil)
        player.settled(player.layers[1].id)
        #expect(player.layers.map(\.index) == [10])
    }

    @Test func goesOnByItselfAndStopsAtTheLastCard() async throws {
        let player = StoryPlayer(looks(3, seconds: 0.05))
        #expect(try await eventually { player.isLast })
        #expect(!player.bar.isRunning && player.card.isRunning)
    }

    @Test(arguments: [StoryPlayer.Hold.press, .drag, .background, .button, .sheet, .voiceOver])
    func aHoldStopsTheClock(hold: StoryPlayer.Hold) async throws {
        let player = StoryPlayer(looks(3, seconds: 0.2))
        player.hold(hold, true)
        try await Task.sleep(for: .seconds(0.5))
        #expect(player.index == 0)
        let freezes = [.press, .drag, .background].contains(hold)
        #expect(player.card.isRunning == !freezes)
        player.hold(hold, false)
        #expect(try await eventually { player.index > 0 })
    }

    @Test func aCardThatAsksWaitsForTheAnswer() async throws {
        let player = StoryPlayer(looks(3, seconds: 0.2, waits: 1), at: 1)
        try await Task.sleep(for: .seconds(0.5))
        #expect(player.index == 1 && player.fill(at: .now) == 1)
        player.answer()
        #expect(try await eventually { player.index == 2 })
    }

    @Test func theGuessIsKeptUntilTheQuestionComesAgain() {
        let player = StoryPlayer(looks(4, waits: 1), at: 1)
        player.answer(.init(name: "Ana", isRight: true))
        player.move(1)
        #expect(player.guess == .init(name: "Ana", isRight: true))
        player.move(1)
        player.move(-1)
        #expect(player.guess != nil)
        player.move(-1)
        #expect(player.guess != nil)
        player.move(1)
        #expect(player.guess == nil)
    }

    @Test func pauseEndsWithTheNextCard() {
        let player = StoryPlayer(looks())
        player.hold(.button, true)
        #expect(player.isPaused)
        player.move(1)
        #expect(!player.isPaused && player.bar.isRunning)
    }

    @Test func standingStillShowsEverythingAtOnce() {
        let player = StoryPlayer(looks(), isStill: true)
        #expect(player.time(of: player.layers[0], at: .now) == .infinity && player.fill(at: .now) == 1 && !player.bar.isRunning)
    }

    @Test func aStopwatchGoesOnWhereItWas() {
        let start = Date(timeIntervalSinceReferenceDate: 1000)
        var watch = Stopwatch()
        #expect(watch.read(at: start) == 0)
        watch.run(true, at: start)
        watch.run(false, at: start + 2)
        #expect(watch.read(at: start + 50) == 2)
        watch.run(true, at: start + 50)
        #expect(watch.read(at: start + 51.5) == 3.5)
    }
}
