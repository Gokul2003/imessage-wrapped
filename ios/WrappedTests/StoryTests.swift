import Foundation
import Testing
@testable import Wrapped

/// The example of the app, read from the folder of the project: the tests also run without the app (`swift test`).
enum Example {
    static func data() throws -> Data {
        try Data(contentsOf: URL(filePath: #filePath).deletingLastPathComponent().appending(path: "../Wrapped/Resources/Example.json"))
    }
}

/// As JSON, to change it before it is read.
private func example() throws -> [String: Any] {
    try #require(JSONSerialization.jsonObject(with: Example.data()) as? [String: Any])
}

private func read(_ json: [String: Any]) throws -> Story {
    try StoryJSON.decode(JSONSerialization.data(withJSONObject: json))
}

@MainActor
struct StoryTests {
    @Test func theExampleFillsEveryCard() throws {
        #expect(Deck(try read(example())).cards.map(\.id) == CardID.allCases)
    }

    @Test func everyCardSaysWhatItShows() throws {
        for card in Deck(try read(example())).cards {
            #expect(card.label.count > 10, "\(card.id)")
        }
    }

    /// The parts of the story, and the card that disappears without each. The title and the last card always stay.
    nonisolated static let parts: [(String, CardID)] = [
        ("total", .total), ("guess", .guess), ("number_one", .numberone), ("periods", .months), ("newcomer", .newcomer), ("streak", .streak),
        ("groups", .groups), ("busiest_day", .busiest), ("clock", .clock), ("reply", .reply), ("emoji", .emoji), ("phrases", .phrases), ("persona", .persona),
    ]

    @Test(arguments: parts)
    func aPartThatIsMissingOrDamagedOnlyCostsItsCard(part: String, card: CardID) throws {
        let damages: [Any] = [NSNull(), "garbage", [String: String]()]
        for damage in damages {
            var json = try example()
            json[part] = damage
            let left = Deck(try read(json)).cards.map(\.id)
            #expect(!left.contains(card), "with \(part) = \(damage)")
            #expect(left.contains(.intro) && left.contains(.summary))
            #expect(left.count >= CardID.allCases.count - 3, "\(part) = \(damage) cost too much: \(left)")
        }
    }

    @Test func nothingAtAllIsNoStory() {
        for text in ["", "{}", "[]", "null", "<html>", "{\"total\": 5"] {
            #expect(throws: Library.Problem.unreadable) { try Library.open(Data(text.utf8)) }
        }
    }

    @Test func whatANewerMacAddsIsIgnored() throws {
        var json = try example()
        json["something_new"] = ["a": [1, 2, 3]]
        #expect(try read(json) == read(example()))
    }

    @Test func namesStayAsTheyAre() throws {
        let picture = "data:image/png;base64,iVBORw0KGgo="
        let story = try read(["photos": ["ana_maria_b": picture], "initials": ["ana_maria_b": "AB"]])
        #expect(story.photos.keys.first == "ana_maria_b" && story.initials["ana_maria_b"] == "AB")
    }

    @Test func aDamagedPictureDoesNotCostTheOthers() throws {
        let story = try read(["photos": ["Ana": "data:image/png;base64,iVBORw0KGgo=", "Ben": "data:image/png;base64,***", "Cleo": NSNull(), "Dan": "https://example.com/a.png"]])
        #expect(Array(story.photos.keys) == ["Ana"])
    }

    @Test func days() {
        #expect(Day("2026-12-20") == Day(2026, 12, 20))
        #expect(Day("2026-12-20T10:00:00") == Day(2026, 12, 20))
        #expect(Day("2026-13-01") == nil && Day("soon") == nil && Day("") == nil)
        #expect(Day(2026, 3, 1).dayBefore == Day(2026, 2, 28) && Day(2024, 3, 1).dayBefore == Day(2024, 2, 29))
        #expect(Day(2026, 12, 20).weekday == 0)
        #expect(Day(2025, 12, 31) < Day(2026, 1, 1))
    }
}
