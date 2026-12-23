import Foundation
import Testing
@testable import Wrapped

/// The word lists that come with the app.
let vocabulary: Vocabulary = {
    let file = URL(filePath: #filePath).deletingLastPathComponent().appending(path: "../Wrapped/Resources/Words.deflate")
    return try! Vocabulary(Data(contentsOf: file))
}()

/// An invented history, and the stories that the Mac makes of it. ios/Tools/make_histories.py writes them.
struct History: Decodable, CustomTestStringConvertible {
    struct Line: Decodable {
        var at: Int64, text: String, sender: String?, me: Bool?, chat: String, key: String?, group: Bool?, members: [String?]?, service: String?
    }
    var name: String, zone: String, now: Int64
    var messages: [Line]
    var stories: [String: Story]
    var testDescription: String { name }

    /// HISTORIES=FILE counts others, for example a thousand random ones.
    static let all: [History] = {
        let own = URL(filePath: #filePath).deletingLastPathComponent().appending(path: "Histories.deflate")
        let file = ProcessInfo.processInfo.environment["HISTORIES"].map { URL(filePath: $0) } ?? own
        return try! StoryJSON.decode([History].self, (Data(contentsOf: file) as NSData).decompressed(using: .zlib) as Data)
    }()

    var ledger: Ledger {
        messages.reduce(into: Ledger()) { ledger, m in
            ledger.add(Incoming(at: m.at, text: m.text, sender: m.sender, isFromMe: m.me, chat: m.chat, chatKey: m.key, isGroup: m.group, members: m.members, service: m.service),
                       vocabulary: vocabulary)
        }
    }
}

struct CountingTests {
    @Test(arguments: History.all) func thePhoneCountsLikeTheMac(_ history: History) throws {
        let ledger = history.ledger, sorted = Sorter.sort(ledger, zone: TimeZone(identifier: history.zone)!, now: history.now)
        for (period, year) in [("2026", 2026), ("all", nil)] {
            let story = StoryCounter(sorted, ledger, year: year)?.story(vocabulary)
            guard let want = history.stories[period] else {
                #expect(story == nil, "\(period)")
                continue
            }
            for difference in differences(try #require(story), want) { Issue.record("\(history.name), \(period): \(difference)") }
        }
    }

    /// What is different, part by part.
    private func differences(_ got: Story, _ want: Story) -> [String] {
        var got = got, want = want
        // Not known when only the name of a group is. The card leaves it out then
        for i in (want.groups?.top ?? []).indices where i < got.groups?.top?.count ?? 0 {
            if got.groups!.top![i].members == nil { want.groups!.top![i].members = nil }
            if got.groups!.top![i].named == nil { want.groups!.top![i].named = nil }
        }
        // The sign that asks for a picture cannot be seen
        func plain(_ value: Any) -> String { "\(value)".replacing("\u{FE0F}", with: "").replacing("\\u{FE0F}", with: "") }
        return zip(Mirror(reflecting: got).children, Mirror(reflecting: want).children).compactMap { got, want in
            plain(got.value) == plain(want.value) ? nil : "\(got.label!)\n  phone \(plain(got.value))\n  Mac   \(plain(want.value))"
        }
    }
}

/// Nothing on a phone says which texts are yours. The histories cannot test that: they get their stories from the same guess.
struct WhoYouAreTests {
    /// "Ana: Ana, You" is a chat called Ana in which these two write ten texts each. "?" has no name.
    private func story(_ chats: String...) throws -> (Story, Ledger) {
        var ledger = Ledger(), at: Int64 = 1_780_000_000_000
        for chat in chats {
            let parts = chat.split(separator: ": ").map(String.init), writers = parts[1].split(separator: ", ").map(String.init)
            for writer in Array(repeating: writers, count: 10).joined() {
                at += 60_000
                ledger.add(Incoming(at: at, text: "ok", sender: writer == "?" ? nil : writer, chat: parts[0]), vocabulary: vocabulary)
            }
        }
        return (try #require(StoryCounter(Sorter.sort(ledger, zone: .gmt, now: at), ledger, year: nil)).story(nil), ledger)
    }

    @Test func yourTextsCarryYourName() throws {
        let (story, ledger) = try story("Ana: Ana, You", "Ben @ Work: Ben @ Work, You", "Lake: Ana, Ben @ Work, ?, You")
        #expect(story.total == 80 && story.sent == 30 && Set(story.topPeople.map(\.name)) == ["Ana", "Ben @ Work"])
        #expect(!Sorter.mayMistakeOthersForYou(ledger))
    }

    @Test func youHaveNoCard() throws {
        // The group called Mom must not make Dad "you"
        let (story, ledger) = try story("Ana: Ana, ?", "Ben: Ben, ?", "Mom: Mom, Dad", "Lake: Ana, Ben, ?")
        #expect(story.total == 80 && story.sent == 30 && story.topPeople.count == 2)
        #expect(Sorter.mayMistakeOthersForYou(ledger))
    }

    @Test func nobodyYouWriteToIsSaved() throws {
        let (story, ledger) = try story("+1 (202) 555-0143: ?, You", "+1 (202) 555-0187: ?, You", "Lake: Ana, Ben, You")
        #expect(story.total == 70 && story.sent == 30 && story.topPeople.map(\.name) == ["Unsaved ·0143", "Unsaved ·0187"])
        #expect(!Sorter.mayMistakeOthersForYou(ledger))
    }
}

/// Reading in parts, stopping and going on.
struct TallyTests {
    private let folder = URL.temporaryDirectory.appending(path: "tally-\(UUID().uuidString)")
    private let zone = TimeZone(identifier: "America/Chicago")!

    private func time(_ month: Int, _ day: Int, _ hour: Int = 12, _ minute: Int = 0) -> Int64 {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        return Int64(calendar.date(from: DateComponents(year: 2026, month: month, day: day, hour: hour, minute: minute))!.timeIntervalSince1970 * 1000)
    }

    private func text(_ text: String, at: Int64, from sender: String?, in chat: String = "Ana Cruz") -> Incoming {
        Incoming(at: at, text: text, sender: sender, isFromMe: nil, chat: chat)
    }

    /// Ten days in March, a chat with Ana and one with Ben, both ways every day.
    private var days: [Stretch] {
        (1...10).map { day in
            Stretch(span: time(3, day, 0)..<time(3, day + 1, 0), messages: [
                text("Good morning 😂", at: time(3, day, 8), from: "Ana Cruz"), text("Hey there", at: time(3, day, 8, 1), from: "Riley Example"),
                text("Lunch?", at: time(3, day, 12), from: "Riley Example", in: "Ben Ode"), text("yes", at: time(3, day, 12, 5), from: "Ben Ode", in: "Ben Ode"),
                text("Bye 🎉", at: time(3, day, 20), from: "Riley Example"),
            ])
        }
    }

    @Test func theOrderOfTheStretchesDoesNotMatter() async throws {
        let one = Tally(folder: folder.appending(path: "1"), vocabulary: vocabulary), two = Tally(folder: folder.appending(path: "2"), vocabulary: vocabulary)
        for day in days { try await one.take(day) }
        for day in days.shuffled() { try await two.take(day) }
        let story = try #require(try await one.story(year: 2026, zone: zone))
        #expect(try await two.story(year: 2026, zone: zone) == story)
        #expect(story.total == 50 && story.sent == 30 && story.numberOne?.name == "Ana Cruz" && story.streak?.days == 10)
    }

    @Test func itGoesOnAfterAStop() async throws {
        let first = Tally(folder: folder, vocabulary: vocabulary)
        for day in days.suffix(4) { try await first.take(day) }
        let again = Tally(folder: folder, vocabulary: vocabulary), all = time(3, 1, 0)..<time(3, 11, 0)
        #expect(await again.count == 20)
        #expect(try await again.story(year: 2026, zone: zone) == first.story(year: 2026, zone: zone))
        #expect(await again.missing(in: all) == [time(3, 1, 0)..<time(3, 7, 0)])
        for day in days { try await again.take(day) }        // Those that are there already are not counted twice
        #expect(await again.count == 50)
        #expect(await again.missing(in: all).isEmpty)
        await again.forget()
        #expect(await again.count == 0)
        #expect(try await again.story(year: 2026, zone: zone) == nil)
        #expect(!FileManager.default.fileExists(atPath: folder.path))
    }

    @Test func missingPartsComeNewestFirst() async throws {
        let tally = Tally(folder: folder, vocabulary: vocabulary)
        for day in [2, 3, 7] { try await tally.take(days[day - 1]) }
        #expect(await tally.missing(in: time(3, 1, 0)..<time(3, 11, 0)) == [time(3, 8, 0)..<time(3, 11, 0), time(3, 4, 0)..<time(3, 7, 0), time(3, 1, 0)..<time(3, 2, 0)])
        #expect(await tally.missing(in: time(3, 2, 6)..<time(3, 3, 6)).isEmpty)
    }

    /// A damaged file, or one of an older version, is read again.
    @Test func aDamagedStretchIsMissing() async throws {
        let tally = Tally(folder: folder, vocabulary: vocabulary), both = time(3, 1, 0)..<time(3, 3, 0)
        try await tally.take(days[0])
        try await tally.take(days[1])
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).sorted { $0.path < $1.path }
        try Data(contentsOf: files[0]).dropLast(20).write(to: files[0])
        let again = Tally(folder: folder, vocabulary: vocabulary)
        #expect(await again.missing(in: both).isEmpty)
        #expect(await again.count == 10)
        #expect(try await again.story(year: 2026, zone: zone)?.total == 5)
        #expect(await again.missing(in: both) == [time(3, 1, 0)..<time(3, 2, 0)])
        #expect(await Tally(folder: folder, vocabulary: vocabulary).count == 5)
    }

    /// Two files for the same time must never count twice, whatever happened.
    @Test func overlappingFilesCountOnce() async throws {
        let tally = Tally(folder: folder, vocabulary: vocabulary)
        try await tally.take(days[0])
        let file = try #require(FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).first)
        try Data(contentsOf: file).write(to: folder.appending(path: "\(time(3, 1, 0))-\(time(3, 1, 13))-5.json"))
        try Data("x".utf8).write(to: folder.appending(path: "notes.txt"))
        let again = Tally(folder: folder, vocabulary: vocabulary)
        #expect(await again.count == 5)
        #expect(try await again.story(year: 2026, zone: zone)?.total == 5)
    }

    /// What is on the disk must not be a copy of the messages.
    @Test func noTextIsKept() async throws {
        let tally = Tally(folder: folder, vocabulary: vocabulary)
        try await tally.take(Stretch(span: time(3, 1, 0)..<time(3, 2, 0), messages: [
            text("My password is Tangerine-4471, tell Quentin at quentin@example.com", at: time(3, 1), from: "Riley Example"), text("Pregnant!", at: time(3, 1, 13), from: "Ana Cruz"),
        ]))
        let file = try #require(FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).first)
        let kept = try String(contentsOf: file, encoding: .utf8).lowercased()
        for word in ["tangerine-4471", "4471", "quentin", "password", "example.com", "pregnant"] { #expect(!kept.contains(word), "\(word)") }
        #expect(kept.contains("ana cruz") && kept.contains("tell"))
    }

    @Test func aStoryOfThePhoneIsSavedLikeOneOfTheMac() async throws {
        let example = try StoryJSON.decode(Example.data())
        #expect(try StoryJSON.decode(StoryJSON.encode(example)) == example)
    }
}
