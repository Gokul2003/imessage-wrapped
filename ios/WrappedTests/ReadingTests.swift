import Foundation
import Testing
@testable import Wrapped

/// What ios/Tools/make_shortcut.py builds, on a phone that is not there.
@MainActor private struct FakeShortcut {
    var messages: [Incoming]
    /// iOS leaves an empty field out of a list. `alsoWhole`: and the message itself is no text when it has none.
    var losesEmptyTexts = false, alsoWhole = false

    /// False: it was stopped after so many rounds.
    func run(_ reading: Reading, rounds: Int = 4000) async -> Bool {
        let run = await reading.begin(version: Shortcut.version)
        for _ in 0..<rounds {
            let step = await reading.next(run: run)
            switch step {
            case .done: return true
            case .rest: continue
            case .read, .whole, .one: await reading.take(find(reading.asked, step), run: run)
            }
        }
        return false
    }

    /// The newest first, up to the limit, like "Find Messages" does.
    func find(_ span: Range<Date>, _ step: Reading.Next) -> Handover {
        func milliseconds(_ date: Date) -> Int64 { Int64((date.timeIntervalSince1970 * 1000).rounded()) }
        let start = milliseconds(span.lowerBound), end = milliseconds(span.upperBound)
        let found = messages.filter { $0.at > start && $0.at < end }.suffix(ReadingPlan.most).reversed()
        let date = Date.ISO8601FormatStyle(timeZone: TimeZone(identifier: "America/Chicago")!)
        func time(_ m: Incoming) -> String { Date(timeIntervalSince1970: Double(m.at) / 1000).formatted(date) }
        func joined(_ fields: [String]) -> String { fields.joined(separator: "\(Handover.betweenMessages)") }
        if step == .one {
            return Handover(count: found.count, rows: joined(found.map { m in
                [time(m), m.sender ?? "", m.chat, "unspecified", m.text].joined(separator: "\(Handover.betweenFields)")
            }))
        }
        return Handover(count: found.count, dates: joined(found.map(time)), people: joined(found.map { $0.sender ?? "" }), chats: joined(found.map(\.chat)),
                        texts: joined(found.map(\.text).filter { !(step == .read ? losesEmptyTexts : alsoWhole) || !$0.isEmpty }), kinds: joined(found.map { _ in "unspecified" }))
    }
}

@MainActor struct ReadingTests {
    private let folder = URL.temporaryDirectory.appending(path: "reading-\(UUID().uuidString)")
    private let zone = TimeZone(identifier: "America/Chicago")!
    private let now = Date(timeIntervalSince1970: 1_796_000_000)       // November 30, 2026

    private func reading(_ zone: TimeZone? = nil, now: Date? = nil) -> Reading {
        let now = now ?? self.now
        return Reading(folder: folder, vocabulary: vocabulary, zone: zone ?? self.zone, now: { now })
    }

    /// About `count` messages of this year, more of them lately, with three friends and one group.
    private func year(_ count: Int) -> [Incoming] {
        var random = Seeded(state: 7)
        let start = Int64(now.timeIntervalSince1970) - 330 * 86_400
        return (0..<count).map { i in
            let chat = ["Ana Cruz", "Ben Ode", "Chloé Dupont", "Lake Trip"][Int.random(in: 0..<4, using: &random)]
            let other = chat == "Lake Trip" ? ["Ana Cruz", "Ben Ode", "Dan Pike"][Int.random(in: 0..<3, using: &random)] : chat
            let at = start + Int64(pow(Double.random(in: 0..<1, using: &random), 0.6) * 330 * 86_400)
            return Incoming(at: at * 1000, text: ["ok sounds good 😂", "say less", "", "see you at eight"][i % 4], sender: Bool.random(using: &random) ? "Riley Example" : other,
                            isFromMe: nil, chat: chat)
        }.sorted { $0.at < $1.at }
    }

    /// The story of these messages, counted without all of this.
    private func story(_ messages: [Incoming]) throws -> Story {
        let ledger = messages.reduce(into: Ledger()) { $0.add($1, vocabulary: vocabulary) }
        return try #require(StoryCounter(Sorter.sort(ledger, zone: zone, now: Int64(now.timeIntervalSince1970 * 1000)), ledger, year: 2026)).story(vocabulary)
    }

    @Test(arguments: [(false, false), (true, false), (true, true)]) func theWholeYearComesOver(losesEmptyTexts: Bool, alsoWhole: Bool) async throws {
        let messages = year(6000), reading = reading()
        #expect(await FakeShortcut(messages: messages, losesEmptyTexts: losesEmptyTexts, alsoWhole: alsoWhole).run(reading))
        #expect(reading.phase == .complete && reading.count == messages.count && reading.share == 1)
        #expect(try StoryJSON.decode(#require(await reading.story())) == story(messages))
        await reading.forget()
        #expect(!reading.isUnderWay && !FileManager.default.fileExists(atPath: folder.path))
    }

    @Test func itGoesOnWhereItStopped() async throws {
        let messages = year(4000), shortcut = FakeShortcut(messages: messages)
        var rounds = 0, count = 0
        while true {
            // A new one every time, as if iOS had ended the app in between
            let reading = reading()
            rounds += 1
            let isDone = await shortcut.run(reading, rounds: 5)
            #expect(reading.count >= count && rounds < 40)
            count = reading.count
            if isDone { break }
        }
        #expect(count == messages.count)
        let again = reading()
        #expect(again.isUnderWay)
        #expect(try StoryJSON.decode(#require(await again.story())) == story(messages))
    }

    /// Most of a year is read in searches of a good size: none is wasted, and few are nearly empty.
    @Test func itTakesFewSearches() async throws {
        let reading = reading()
        #expect(await FakeShortcut(messages: year(10_000)).run(reading))
        #expect(reading.signs < 2 * 10_000 / 60)
    }

    /// A thousand texts in ten minutes are more than a search finds at once.
    @Test func aBusyHourIsReadInSmallerParts() async throws {
        let start = Int64(now.timeIntervalSince1970) - 5 * 86_400
        let messages = (0..<3000).map { i in
            Incoming(at: (start + Int64(i) * 6 / 10) * 1000, text: "ok", sender: i % 2 == 0 ? "Ana Cruz" : "Riley Example", isFromMe: nil, chat: "Ana Cruz")
        }
        let reading = reading()
        #expect(await FakeShortcut(messages: messages).run(reading))
        #expect(reading.count == 3000)
        #expect(try StoryJSON.decode(#require(await reading.story())).total == 3000)
    }

    /// The messages may still be on their way to a new phone.
    @Test func whenThereWasNothingItLooksAgain() async throws {
        let reading = reading()
        #expect(await FakeShortcut(messages: []).run(reading))
        #expect(try await reading.story() == nil)
        await reading.hasNothing()
        #expect(reading.phase == .failed(.nothing) && !reading.isUnderWay)
        #expect(await FakeShortcut(messages: year(300)).run(reading))
        #expect(reading.count == 300)
    }

    /// Somebody goes on weeks later, or only next year.
    @Test(arguments: [(20, 2026), (90, 2026)]) func whatCameInBetweenIsReadToo(days: Int, year: Int) async throws {
        let messages = self.year(3000), before = now.addingTimeInterval(-Double(days) * 86_400)
        let stops = reading(now: before)
        #expect(await !FakeShortcut(messages: messages.filter { $0.at < Int64(before.timeIntervalSince1970) * 1000 }).run(stops, rounds: 4))
        let goesOn = reading()
        #expect(await FakeShortcut(messages: messages).run(goesOn))
        #expect(goesOn.count == messages.count)
        let later = ReadingPlan(now: now.addingTimeInterval(90 * 86_400), zone: zone)
        var plan = ReadingPlan(now: before, zone: zone)
        plan.begin(later)
        #expect(later.year == 2027 && plan.year == year && plan.to == later.from)
    }

    @Test func nothingIsLeftWhenItIsDeletedInTheMiddle() async throws {
        for _ in 0..<20 {
            let reading = reading(), messages = year(600)
            async let run = FakeShortcut(messages: messages).run(reading)
            while reading.count == 0 { await Task.yield() }
            await reading.forget()
            _ = await run
            #expect(!reading.isUnderWay && !FileManager.default.fileExists(atPath: folder.path))
        }
    }

    /// The shortcut is still looking for something when everything is deleted and started again. What it finds is no answer to the new question.
    @Test func aDeletedRunIsNotTakenForTheNewOne() async throws {
        let messages = year(3000), shortcut = FakeShortcut(messages: messages), reading = reading()
        #expect(await !shortcut.run(reading, rounds: 5))
        let old = await reading.begin(version: "1"), step = await reading.next(run: old), late = shortcut.find(reading.asked, step)
        await reading.forget()
        let new = await reading.begin(version: "1")
        #expect(await reading.next(run: new) == .read)
        await reading.take(late, run: old)
        #expect(await reading.next(run: old) == .done)
        #expect(await shortcut.run(reading))
        #expect(reading.count == messages.count)
    }

    /// Midnight at New Year in big groups, a prank, an import that gave everything the same time.
    @Test(arguments: [(160, 60), (300, 60), (900, 300), (150, 1)]) func moreInAMinuteThanASearchFinds(many: Int, seconds: Int) async throws {
        let start = Int64(now.timeIntervalSince1970) - 40 * 86_400
        let burst = (0..<many).map { Incoming(at: (start + Int64($0 * seconds / many)) * 1000, text: "ok", sender: "Ana Cruz", isFromMe: nil, chat: "Lake Trip") }
        let messages = (year(2000) + burst).sorted { $0.at < $1.at }, reading = reading()
        #expect(await FakeShortcut(messages: messages).run(reading, rounds: 200))
        #expect(reading.count == messages.count)
    }

    @Test func anOlderRunEnds() async {
        let reading = reading()
        let first = await reading.begin(version: "1"), second = await reading.begin(version: "1")
        #expect(await reading.next(run: first) == .done)
        #expect(await reading.next(run: second) == .read)
        #expect(await reading.next(run: reading.begin(version: "0")) == .done)
        #expect(reading.phase == .failed(.oldShortcut))
    }

    @Test func theLastThirtyDaysCanBePlayedFirst() async throws {
        let reading = reading(now: .now), messages = year(8000).map { m in
            var m = m
            m.at += Int64(Date.now.timeIntervalSince(now)) * 1000
            return m
        }
        var rounds = 1
        while !reading.canPlayAlready, rounds < 100 {
            _ = await FakeShortcut(messages: messages).run(reading, rounds: 1)
            rounds += 1
        }
        #expect(reading.count > 100 && reading.count < messages.count)
        #expect(try await reading.story() != nil)
    }

    /// The nasty histories of CountingTests, as an iPhone would hand them over.
    @Test(arguments: History.all.filter { !$0.name.hasPrefix("known") && !$0.name.hasSuffix("long") }) func nothingIsLostOnTheWay(_ history: History) async throws {
        let zone = TimeZone(identifier: history.zone)!, now = Date(timeIntervalSince1970: Double(history.now) / 1000)
        let year = ReadingPlan(now: now, zone: zone).span
        let messages = history.messages.filter { year.contains($0.at) && $0.at <= history.now }.map {
            Incoming(at: $0.at, text: $0.text, sender: $0.sender, isFromMe: nil, chat: $0.chat)
        }
        let reading = reading(zone, now: now)
        #expect(await FakeShortcut(messages: messages).run(reading))
        #expect(reading.count == messages.count { !TextRules.isTapback(TextRules.clean($0.text)) })
        let ledger = messages.reduce(into: Ledger()) { $0.add($1, vocabulary: vocabulary) }
        let want = StoryCounter(Sorter.sort(ledger, zone: zone, now: history.now), ledger, year: 2026)?.story(vocabulary)
        #expect(try await reading.story().map(StoryJSON.decode) == want)
        await reading.forget()
    }
}

struct HandoverTests {
    private func messages(_ count: Int, _ dates: String, _ people: String, _ chats: String, _ texts: String, _ kinds: String = "") -> [Incoming]? {
        func field(_ text: String) -> String { String(String.UnicodeScalarView(text.unicodeScalars.map { $0 == "|" ? "\u{241E}" : $0 })) }
        return Handover(count: count, dates: field(dates), people: field(people), chats: field(chats), texts: field(texts), kinds: field(kinds)).content?.messages
    }

    @Test(arguments: [("2026-12-22T21:16:57-05:00", 1_797_992_217_000), ("2026-12-23T02:16:57Z", 1_797_992_217_000), ("2026-12-23T02:16:57.250Z", 1_797_992_217_250),
                      ("2026-12-23T07:46:57+0530", 1_797_992_217_000), (" 2026-12-22T21:16:57-05 ", 1_797_992_217_000)] as [(String, Int64)])
    func aTime(_ text: String, _ milliseconds: Int64) { #expect(Handover.time(text[...]) == milliseconds) }

    @Test(arguments: ["", "Dec 22, 2026 at 9:16 PM", "2026-12-22", "2026-13-22T21:16:57Z", "2026-12-22T21:16:57"])
    func noTime(_ text: String) { #expect(Handover.time(text[...]) == nil) }

    @Test func fieldsThatDoNotLineUpAreRefused() {
        let dates = "2026-12-22T10:00:00Z|2026-12-22T09:00:00Z"
        #expect(messages(2, dates, "Ana|Me", "Ana|Ana", "hi|hello")?.map(\.text) == ["hello", "hi"])
        #expect(messages(2, dates, "Ana|", "Ana|Ana", "|hello")?.map(\.sender) == [nil, "Ana"])
        #expect(messages(2, dates, "Ana|Me", "Ana|Ana", "hi") == nil)
        #expect(messages(3, dates, "Ana|Me", "Ana|Ana", "hi|hello") == nil)
        #expect(messages(0, "", "", "", "") == [])
    }

    @Test func whatIsNoMessageIsLeftOut() {
        let dates = "2026-12-22T09:00:00Z|2026-12-22T10:00:00Z|2026-12-22T11:00:00Z", text = "a|b|c"
        #expect(messages(3, dates, "||", "x|x|x", text, "unspecified|Reaction|sticker")?.map(\.text) == ["a"])
        #expect(messages(3, dates, "||", "x|x|x", text, "Nachricht|Reaktion|Nachricht")?.map(\.text) == ["a", "c"])
        #expect(messages(3, dates, "||", "x|x|x", text, "a kind is missing")?.map(\.text) == ["a", "b", "c"])
    }

    /// Phone numbers come with marks for the direction of writing.
    @Test func invisibleMarksGo() {
        #expect(messages(1, "2026-12-22T09:00:00Z", "\u{202A}+1 (202) 555-0143\u{202C} ", "\u{2068}Ana\u{2069}", "\u{200F}hi")?.first
                == Incoming(at: 1_797_930_000_000, text: "\u{200F}hi", sender: "+1 (202) 555-0143", isFromMe: nil, chat: "Ana"))
    }

    @Test func aTextThatMeltsIntoTheSignBeforeIt() {
        let dates = "2026-12-22T09:00:00Z|2026-12-22T10:00:00Z"
        #expect(messages(2, dates, "|", "x|x", "a|\u{1F3FD}")?.map(\.text) == ["a", "\u{1F3FD}"])
    }

    /// The search found as many as it may. Everything after the oldest second of them is there.
    @Test func whatIsCompleteInACutSearch() {
        func complete(_ dates: String) -> Range<Int64>? {
            Handover(count: 3, rows: dates.split(separator: "|").map { "2026-12-22T09:00:0\($0)Z\u{241F}\u{241F}x\u{241F}\u{241F}hi" }.joined(separator: "\u{241E}"))
                .content?.complete(in: 1_797_930_000_000..<1_797_930_060_000)
        }
        #expect(complete("9|4|4") == 1_797_930_005_000..<1_797_930_060_000)
        #expect(complete("4|4|9") == 1_797_930_000_000..<1_797_930_009_000)
        #expect(complete("4|9|5") == nil)
        #expect(complete("0|0|0") == nil)
    }

    /// Somebody typed the sign that stands between two messages.
    @Test func oneByOneNothingCanGoWrong() {
        let rows = "2026-12-22T09:00:00Z\u{241F}Ana\u{241F}Ana\u{241F}message\u{241F}a \u{241E} b \u{241F} c\u{241E}2026-12-22T10:00:00Z\u{241F}\u{241F}Ana\u{241F}message\u{241F}"
        #expect(Handover(count: 2, rows: rows).content?.messages.map(\.text) == ["a \u{241E} b \u{241F} c", ""])
    }
}

/// The same numbers every time.
private struct Seeded: RandomNumberGenerator {
    var state: UInt64
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}
