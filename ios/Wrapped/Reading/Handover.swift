import Foundation

/// What the shortcut hands over for one stretch of time: each field of all its messages as one text, because iOS does not let a shortcut
/// give a long list to an app. What the fields look like was seen on iOS 26 and 27:
///
/// - A text you sent carries your own name, or none when you have no card in Contacts.
/// - Somebody who is not in Contacts has no name.
/// - A chat with one person is called like that person, a group by its name or after its people.
struct Handover: Sendable {
    /// Signs that nobody types.
    static let betweenMessages: Unicode.Scalar = "\u{241E}", betweenFields: Unicode.Scalar = "\u{241F}"

    var count: Int
    var dates = "", people = "", chats = "", texts = "", kinds = ""
    /// The slow way: all fields of the first message, then all of the second one. An empty field cannot get lost here.
    var rows = ""

    struct Content {
        /// Oldest first, without what is no message.
        var messages: [Incoming] = []
        /// From the first to the last thing that came, messages or not. nil when they came in no order.
        var span: ClosedRange<Int64>?
        var isNewestFirst = false

        /// The part of `asked` that is complete although the search found as many as it may: only what is on the far side was left out.
        func complete(in asked: Range<Int64>) -> Range<Int64>? {
            // All in one second: no order, and nobody knows on which side something was left out
            guard let span, span.lowerBound < span.upperBound else { return nil }
            // Something else of the same second may be missing
            let second: Int64 = 1000, first = isNewestFirst ? max(asked.lowerBound, (span.lowerBound / second + 1) * second) : asked.lowerBound
            let end = isNewestFirst ? asked.upperBound : min(asked.upperBound, span.upperBound / second * second)
            return first < end ? first..<end : nil
        }
    }

    /// nil when the fields do not belong together line by line.
    var content: Content? {
        guard count > 0 else { return Content() }
        guard let lines = rows.isEmpty ? byField : byMessage else { return nil }
        let isMessage = Self.whatIsAMessage(lines.map(\.kind)), first = lines.first!.at, last = lines.last!.at, isNewestFirst = first > last
        let messages = lines.filter { isMessage($0.kind) }.map {
            Incoming(at: $0.at, text: $0.text, sender: $0.person.isEmpty ? nil : $0.person, chat: $0.chat)
        }
        let isInOrder = zip(lines, lines.dropFirst()).allSatisfy { isNewestFirst ? $0.at >= $1.at : $0.at <= $1.at }
        // Within one second the order of the source counts, and it may be the other way round
        return Content(messages: isNewestFirst ? messages.reversed() : messages, span: isInOrder ? min(first, last)...max(first, last) : nil, isNewestFirst: isNewestFirst)
    }

    private struct Line { var at: Int64, person: String, chat: String, text: String, kind: String }

    private var byField: [Line]? {
        func split(_ field: String) -> [Substring] { Self.split(field[...], Self.betweenMessages) }
        let dates = split(dates).compactMap(Self.time), people = split(people), chats = split(chats), texts = split(texts), kinds = split(kinds)
        guard [dates.count, people.count, chats.count, texts.count].allSatisfy({ $0 == count }) else { return nil }
        return dates.indices.map {
            // The story can do without the kind
            Line(at: dates[$0], person: Self.name(people[$0]), chat: Self.name(chats[$0]), text: String(texts[$0]), kind: kinds.count == count ? String(kinds[$0]) : "")
        }
    }

    private var byMessage: [Line]? {
        var lines: [Line] = []
        for row in Self.split(rows[...], Self.betweenMessages) {
            let fields = Self.split(row, Self.betweenFields, most: 5)
            if fields.count == 5, let at = Self.time(fields[0]) {
                lines.append(Line(at: at, person: Self.name(fields[1]), chat: Self.name(fields[2]), text: String(fields[4]), kind: String(fields[3])))
            } else if !lines.isEmpty {
                // The sign was in the text after all
                lines[lines.count - 1].text += "\(Self.betweenMessages)\(row)"
            }
        }
        return lines.isEmpty ? nil : lines
    }

    // MARK: Fields

    /// Not by characters: a text can begin with something that melts into the sign before it, like the colour of a hand.
    private static func split(_ text: Substring, _ sign: Unicode.Scalar, most: Int = .max) -> [Substring] {
        text.unicodeScalars.split(separator: sign, maxSplits: most - 1, omittingEmptySubsequences: false).map(Substring.init)
    }

    /// "2026-12-22T21:16:57-05:00", also with parts of a second and with Z. In milliseconds since 1970.
    static func time(_ text: Substring) -> Int64? {
        let c = Array(text.trimmingCharacters(in: .whitespacesAndNewlines).utf8)
        func number(_ start: Int, _ length: Int) -> Int64? {
            guard start + length <= c.count else { return nil }
            return c[start..<start + length].reduce(Int64?(0)) { n, c in (48...57).contains(c) ? n.map { $0 * 10 + Int64(c - 48) } : nil }
        }
        guard let year = number(0, 4), let month = number(5, 2), let day = number(8, 2), let hour = number(11, 2), let minute = number(14, 2),
              let second = number(17, 2), (1...12).contains(month), (1...31).contains(day) else { return nil }
        var i = 19, thousandths: Int64 = 0, place: Int64 = 100
        if i < c.count, c[i] == UInt8(ascii: ".") || c[i] == UInt8(ascii: ",") {
            i += 1
            while let digit = number(i, 1) {
                thousandths += digit * place
                (i, place) = (i + 1, place / 10)
            }
        }
        guard i < c.count else { return nil }
        var zone: Int64 = 0
        if c[i] != UInt8(ascii: "Z") {
            guard c[i] == UInt8(ascii: "+") || c[i] == UInt8(ascii: "-"), let hours = number(i + 1, 2) else { return nil }
            zone = (hours * 60 + (number(i + 4, 2) ?? number(i + 3, 2) ?? 0)) * (c[i] == UInt8(ascii: "-") ? -60 : 60)
        }
        let days = Int64(Day(Int(year), Int(month), Int(day)).number)
        return (days * 86_400 + hour * 3600 + minute * 60 + second - zone) * 1000 + thousandths
    }

    /// Without the invisible marks that iOS puts around numbers.
    private static func name(_ text: Substring) -> String {
        String(String.UnicodeScalarView(text.unicodeScalars.filter { !(0x200E...0x200F).contains($0.value) && !(0x202A...0x202E).contains($0.value) && !(0x2066...0x2069).contains($0.value) }))
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Reactions, stickers and what is not sent yet are no messages. Should an iPhone in another language call them something else, then
    /// what most messages are is a message.
    private static func whatIsAMessage(_ kinds: [String]) -> (String) -> Bool {
        let others = ["reaction", "tapback", "sticker", "scheduled"]
        func isOther(_ kind: String) -> Bool { others.contains { kind.lowercased().contains($0) } }
        if kinds.contains(where: isOther) { return { kind in !others.contains { kind.lowercased().contains($0) } } }
        let sizes = Dictionary(grouping: kinds) { $0 }.mapValues(\.count)
        guard let most = sizes.max(by: { $0.value < $1.value }), most.value * 5 >= kinds.count * 3 else { return { _ in true } }
        return { $0 == most.key }
    }
}
