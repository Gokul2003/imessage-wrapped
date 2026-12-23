import Foundation

/// The story: `S` of story/data.py. The Mac counted it, or this phone did (`StoryCounter`). The cards only show these numbers.
///
/// Everything is optional. What could not be worked out is missing, and the card that needs it is left out. A part that
/// cannot be read is treated the same way, so a newer Mac and an older app still get along.
struct Story: Codable, Equatable, Sendable {
    enum Mode: String, Codable, Sendable { case year, all }

    var mode = Mode.year
    var year: Int?
    /// "2026", or "2019–2026" for a whole history.
    var periodLabel: String?
    /// "Dec 20": the last day that was counted.
    var through: String?
    var partial = false
    /// There is nothing from before `firstDate`, although the year started earlier.
    var startsLate = false
    var firstDate: Day?
    var lastDate: Day?
    var daysInRange: Int?

    var total: Int?
    var sent: Int?
    var received: Int?
    var averagePerDay: Double?
    var direct: Direct?
    var groups: Groups?
    var wordsSent: Int?

    var topPeople: [Person] = []
    var guess: Guess?
    var numberOne: NumberOne?
    var periods: Periods?
    var newcomer: Newcomer?
    var streak: Streak?
    var busiestDay: BusiestDay?
    var clock: Clock?
    var reply: Reply?
    var emoji: Emoji?
    var phrases: [Phrase] = []
    var persona: Persona?

    var photos: [String: Photo] = [:]
    var initials: [String: String] = [:]

    // MARK: Parts

    struct Direct: Codable, Equatable, Sendable {
        var total: Int?, sent: Int?, received: Int?, people: Int?
    }

    struct Person: Codable, Equatable, Sendable {
        var name: String
        var total: Int
        var share: Double?
    }

    struct Guess: Codable, Equatable, Sendable {
        var options: [String]
        var answer: String
    }

    struct NumberOne: Codable, Equatable, Sendable {
        var name: String
        var total: Int
        var share: Double?
        var perDay: Double?
    }

    struct Periods: Codable, Equatable, Sendable {
        /// "month" or "year".
        var unit: String
        var items: [Item]

        struct Item: Codable, Equatable, Sendable {
            var label: String
            var name: String?
            var count: Int?
        }
    }

    struct Newcomer: Codable, Equatable, Sendable {
        var name: String
        var before: Int
        var now: Int
        var firstDate: Day?
        var perDay: Double?
        var beforeLabel: String?
        var nowLabel: String?
        var beforeInGroups: Int?
        var comparableNote: String?
    }

    struct Streak: Codable, Equatable, Sendable {
        var name: String
        var days: Int
        var start: Day?
        var end: Day?
        var ongoing: Bool?
    }

    struct BusiestDay: Codable, Equatable, Sendable {
        var date: Day
        var count: Int
        var directCount: Int?
        var groupCount: Int?
        /// "person" or "group": the biggest conversation of that day.
        var topKind: String?
        var topName: String?
        var topCount: Int?
        var topPhoto: Photo?
        var timesAverage: Double?
    }

    struct Clock: Codable, Equatable, Sendable {
        var hours: [Int]?
        var peakHour: Int?
        var lateNightShare: Double?
    }

    struct Reply: Codable, Equatable, Sendable {
        var youSec: Double?, themSec: Double?
        var youN: Int?, themN: Int?
        var fastest: Fastest?

        struct Fastest: Codable, Equatable, Sendable {
            var name: String
            var sec: Double
        }
    }

    struct Emoji: Codable, Equatable, Sendable {
        var top: [Rank]
        /// "texts": `n` counts the texts it was in. Anything else: every single use.
        var unit: String?
        var total: Int?
        var distinct: Int?
        /// "sent": only yours.
        var scope: String?

        struct Rank: Codable, Equatable, Sendable {
            var e: String
            var n: Int
        }
    }

    struct Phrase: Codable, Equatable, Sendable {
        var text: String
        var n: Int
    }

    struct Persona: Codable, Equatable, Sendable {
        var id: String?
        var title: String
        var line: String?
        var evidence: [String]?
        var rule: String?
        var scope: String?
    }

    struct Groups: Codable, Equatable, Sendable {
        var total: Int
        var sent: Int?
        var received: Int?
        var count: Int
        var top: [Group]?
        var topTalker: Talker?

        struct Group: Codable, Equatable, Sendable {
            var name: String
            /// False: the name is made of its people.
            var named: Bool?
            var total: Int
            var sent: Int?
            /// Without you.
            var members: Int?
            var photo: Photo?
        }

        struct Talker: Codable, Equatable, Sendable {
            var name: String
            var count: Int
            var chats: Int?
            var photo: Photo?
        }
    }
}

// MARK: - Reading

extension Story {
    /// Keys are snake_case in the file, see `StoryJSON.decode`.
    private enum CodingKeys: String, CodingKey {
        case mode, year, periodLabel, through, partial, startsLate, firstDate, lastDate, daysInRange, total, sent, received
        case averagePerDay = "avgPerDay"
        case direct, groups, wordsSent, topPeople, guess, numberOne, periods, newcomer, streak, busiestDay, clock, reply, emoji
        case phrases, persona, photos, initials
    }

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: CodingKeys.self)
        func part<T: Decodable>(_ key: CodingKeys, as type: T.Type = T.self) -> T? {
            (try? box.decodeIfPresent(T.self, forKey: key)) ?? nil
        }
        mode = part(.mode) ?? .year
        year = part(.year)
        periodLabel = part(.periodLabel)
        through = part(.through)
        partial = part(.partial) ?? false
        startsLate = part(.startsLate) ?? false
        firstDate = part(.firstDate)
        lastDate = part(.lastDate)
        daysInRange = part(.daysInRange)
        total = part(.total)
        sent = part(.sent)
        received = part(.received)
        averagePerDay = part(.averagePerDay)
        direct = part(.direct)
        groups = part(.groups)
        wordsSent = part(.wordsSent)
        topPeople = part(.topPeople) ?? []
        guess = part(.guess)
        numberOne = part(.numberOne)
        periods = part(.periods)
        newcomer = part(.newcomer)
        streak = part(.streak)
        busiestDay = part(.busiestDay)
        clock = part(.clock)
        reply = part(.reply)
        emoji = part(.emoji)
        phrases = part(.phrases) ?? []
        persona = part(.persona)
        photos = part(.photos, as: [String: Maybe<Photo>].self)?.compactMapValues(\.value) ?? [:]
        initials = part(.initials) ?? [:]
    }
}

/// One damaged picture must not cost the others.
private struct Maybe<T: Decodable>: Decodable {
    let value: T?
    init(from decoder: Decoder) { value = try? T(from: decoder) }
}

/// How the story is written down: JSON with snake_case keys, dates as "2026-12-20", pictures as data URIs.
enum StoryJSON {
    static func decode(_ data: Data) throws -> Story { try decode(Story.self, data) }

    static func decode<T: Decodable>(_ type: T.Type, _ data: Data) throws -> T {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .custom { path in
            let key = path[path.count - 1].stringValue
            // Names of people are keys too ("photos", "initials"): those stay exactly as they are
            let inside = path.dropLast().last?.stringValue
            return inside == "photos" || inside == "initials" ? AnyKey(key) : AnyKey(camel(key))
        }
        return try decoder.decode(type, from: data)
    }

    /// A story that this phone counted, written down like the Mac does it.
    static func encode(_ story: Story) throws -> Data {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try encoder.encode(story)
    }

    static func camel(_ key: String) -> String {
        let words = key.split(separator: "_")
        guard let first = words.first, words.count > 1 else { return key }
        return first + words.dropFirst().map { $0.prefix(1).uppercased() + $0.dropFirst() }.joined()
    }

    private struct AnyKey: CodingKey {
        let stringValue: String
        var intValue: Int? { nil }
        init(_ string: String) { stringValue = string }
        init?(stringValue: String) { self.stringValue = stringValue }
        init?(intValue: Int) { nil }
    }
}

/// A calendar day without a time or a time zone, so that it is the same day on the phone as on the Mac.
struct Day: Codable, Equatable, Comparable, Hashable, Sendable {
    let year: Int, month: Int, day: Int

    init(_ year: Int, _ month: Int, _ day: Int) {
        (self.year, self.month, self.day) = (year, month, day)
    }

    /// Reads "2026-12-20"; whatever follows the day is ignored.
    init?(_ text: String) {
        let parts = text.prefix(10).split(separator: "-").map { Int($0) }
        guard parts.count == 3, let y = parts[0], let m = parts[1], let d = parts[2],
              (1...12).contains(m), (1...31).contains(d) else { return nil }
        self.init(y, m, d)
    }

    init(from decoder: Decoder) throws {
        let text = try decoder.singleValueContainer().decode(String.self)
        guard let day = Day(text) else {
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "not a day: \(text)"))
        }
        self = day
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.singleValueContainer()
        try box.encode(String(format: "%04d-%02d-%02d", year, month, day))
    }

    static func < (a: Day, b: Day) -> Bool { (a.year, a.month, a.day) < (b.year, b.month, b.day) }

    /// The number of days since January 1, 1970, and back.
    init(number: Int) {
        let days = number + 719_468, era = days.quotient(146_097), left = days - era * 146_097
        let yearOfEra = (left - left / 1460 + left / 36_524 - left / 146_096) / 365
        let dayOfYear = left - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100), month = (5 * dayOfYear + 2) / 153      // From March on
        self.init(yearOfEra + era * 400 + (month < 10 ? 0 : 1), month < 10 ? month + 3 : month - 9, dayOfYear - (153 * month + 2) / 5 + 1)
    }

    var number: Int {
        let y = month > 2 ? year : year - 1, era = y.quotient(400), yearOfEra = y - era * 400
        let dayOfYear = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1
        return era * 146_097 + yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear - 719_468
    }

    private static let calendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = .gmt
        return calendar
    }()

    private var date: Date { Self.calendar.date(from: DateComponents(year: year, month: month, day: day)) ?? .distantPast }

    /// 0 is Sunday.
    var weekday: Int { Self.calendar.component(.weekday, from: date) - 1 }

    var dayBefore: Day {
        let parts = Self.calendar.dateComponents([.year, .month, .day], from: date.addingTimeInterval(-86_400))
        return Day(parts.year ?? year, parts.month ?? month, parts.day ?? day)
    }
}

private extension Int {
    /// Rounded down, also below zero.
    func quotient(_ by: Int) -> Int { self >= 0 ? self / by : -((-self + by - 1) / by) }
}

/// A small picture that came with the story, kept as the bytes of its file.
struct Photo: Codable, Equatable, Hashable, Sendable {
    let data: Data

    init(data: Data) { self.data = data }

    init(from decoder: Decoder) throws {
        let text = try decoder.singleValueContainer().decode(String.self)
        guard text.hasPrefix("data:image/"), let comma = text.firstIndex(of: ","), text[..<comma].hasSuffix(";base64"),
              let data = Data(base64Encoded: String(text[text.index(after: comma)...])) else {
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "not a picture"))
        }
        self.data = data
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.singleValueContainer()
        try box.encode("data:image/jpeg;base64,\(data.base64EncodedString())")
    }
}
