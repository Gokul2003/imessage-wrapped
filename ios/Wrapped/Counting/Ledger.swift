import CryptoKit
import Foundation

/// What the app keeps of the messages while it reads them: times, names, emoji, and the ordinary words as numbers. The texts themselves
/// are not kept, and neither is a word that is private or in no dictionary, or a name that is no ordinary word, too. All of it is deleted
/// when the story is made.
///
/// The parts of a history can be added in any order, and the story comes out the same.
struct Ledger: Sendable, Equatable {
    enum Side: UInt8, Sendable { case received, sent, unknown }

    struct Row: Sendable, Equatable {
        var at: Int64
        /// The same for the same text, to find second copies. 0 when there are no words, or when no service is known.
        var mark: Int64 = 0
        /// In `chats`.
        var chat: UInt32
        /// In `strings`. 0: somebody without a name, a service that is not known.
        var sender: UInt32
        var service: UInt32
        /// Where its part of `emoji` and of `words` ends. It starts where the one of the row before ends.
        var emojiEnd: UInt32 = 0, wordsEnd: UInt32 = 0
        /// How many words were typed.
        var count: UInt16 = 0
        var side: Side
        var hasText = false
    }

    struct Chat: Sendable, Equatable, Codable {
        var name: UInt32
        var key: UInt32
        var isGroup: Bool?
        /// In order. Everybody with a name who was ever in it.
        var members: [UInt32] = []
        /// How many more there are. nil: not known who is in it.
        var strangers: Int?
    }

    private(set) var rows: [Row] = []
    private(set) var chats: [Chat] = []
    /// Names, emoji, services and ordinary words, each once. The first two stand for "nobody" and "a word that is not ordinary".
    private(set) var strings = ["", "\u{0}"]
    /// Numbers of `strings`.
    private(set) var emoji: [UInt32] = []
    /// Two for one word: its number in `strings`, times two, and one more with a capital letter. 0 is a break: a number, a sign, a link.
    private(set) var words: [UInt32] = []

    private var places = ["": UInt32(0), "\u{0}": 1]
    private var chatPlaces: [Chat: Int] = [:]

    static let unusual: UInt32 = 1

    func emoji(of row: Int) -> ArraySlice<UInt32> { emoji[(row == 0 ? 0 : Int(rows[row - 1].emojiEnd))..<Int(rows[row].emojiEnd)] }
    func words(of row: Int) -> ArraySlice<UInt32> { words[(row == 0 ? 0 : Int(rows[row - 1].wordsEnd))..<Int(rows[row].wordsEnd)] }

    private mutating func place(of string: String?) -> UInt32 {
        guard let string else { return 0 }
        if let place = places[string] { return place }
        let place = UInt32(strings.count)
        strings.append(string)
        places[string] = place
        return place
    }

    private mutating func place(of chat: Chat) -> Int {
        var bare = chat
        (bare.members, bare.strangers) = ([], nil)
        guard let place = chatPlaces[bare] else {
            chatPlaces[bare] = chats.count
            chats.append(chat)
            return chats.count - 1
        }
        if chat.strangers != nil, chats[place] != chat {
            chats[place].members = Set(chats[place].members).union(chat.members).sorted()
            chats[place].strangers = max(chats[place].strangers ?? 0, chat.strangers ?? 0)
        }
        return place
    }

    // MARK: Adding

    /// Takes over what counts in a message. A tapback that came as a text does not.
    mutating func add(_ message: Incoming, vocabulary: Vocabulary) {
        let text = TextRules.clean(message.text)
        guard !TextRules.isTapback(text) else { return }
        let members = message.members.map { $0.compactMap { place(of: $0) }.filter { $0 != 0 } }
        let chat = Chat(name: place(of: message.chat), key: place(of: message.chatKey), isGroup: message.isGroup,
                        members: Set(members ?? []).sorted(), strangers: message.members.map { $0.count { $0 == nil } })
        var row = Row(at: message.at, chat: UInt32(place(of: chat)), sender: place(of: message.sender), service: place(of: message.service),
                      side: message.isFromMe.map { $0 ? .sent : .received } ?? .unknown, hasText: !text.isEmpty)
        if row.hasText {
            if row.service != 0 {
                row.mark = SHA256.hash(data: Data(text.utf8)).withUnsafeBytes { $0.loadUnaligned(as: Int64.self) } | 1
            }
            row.count = UInt16(clamping: TextRules.wordCount(text))
            for e in TextRules.emoji(in: text) { emoji.append(place(of: e)) }
            vocabulary.read(text) { word in
                switch word {
                case .pause: words.append(0)
                case .unusual(let capital): words.append(Self.unusual << 1 | (capital ? 1 : 0))
                case .ordinary(let form, let capital): words.append(place(of: form) << 1 | (capital ? 1 : 0))
                }
            }
        }
        row.emojiEnd = UInt32(emoji.count)
        row.wordsEnd = UInt32(words.count)
        rows.append(row)
    }

    mutating func add(_ other: Ledger) {
        let string = other.strings.map { place(of: $0) }
        let chat = other.chats.map { c in
            UInt32(place(of: Chat(name: string[Int(c.name)], key: string[Int(c.key)], isGroup: c.isGroup,
                                  members: c.members.map { string[Int($0)] }.sorted(), strangers: c.strangers)))
        }
        let emojiStart = UInt32(emoji.count), wordsStart = UInt32(words.count)
        emoji += other.emoji.map { string[Int($0)] }
        words += other.words.map { string[Int($0 >> 1)] << 1 | $0 & 1 }
        rows += other.rows.map {
            var row = $0
            row.chat = chat[Int(row.chat)]
            row.sender = string[Int(row.sender)]
            row.service = string[Int(row.service)]
            row.emojiEnd += emojiStart
            row.wordsEnd += wordsStart
            return row
        }
    }

    static func == (a: Ledger, b: Ledger) -> Bool {
        a.rows == b.rows && a.chats == b.chats && a.strings == b.strings && a.emoji == b.emoji && a.words == b.words
    }
}

extension Ledger.Chat: Hashable {}

// MARK: - As a file

extension Ledger: Codable {
    private enum Key: String, CodingKey { case version, rows, chats, strings, emoji, words }
    private static let version = 1

    /// Nine numbers for a row: much smaller than with names in front of them.
    private var numbers: [Int64] {
        var emojiStart: UInt32 = 0, wordsStart: UInt32 = 0
        return rows.flatMap { r in
            defer { (emojiStart, wordsStart) = (r.emojiEnd, r.wordsEnd) }
            return [r.at, r.mark, Int64(r.chat), Int64(r.sender), Int64(r.service), Int64(r.emojiEnd - emojiStart), Int64(r.wordsEnd - wordsStart),
                    Int64(r.count), Int64(r.side.rawValue) << 1 | (r.hasText ? 1 : 0)]
        }
    }

    func encode(to encoder: Encoder) throws {
        var box = encoder.container(keyedBy: Key.self)
        try box.encode(Self.version, forKey: .version)
        try box.encode(numbers, forKey: .rows)
        try box.encode(chats, forKey: .chats)
        try box.encode(strings, forKey: .strings)
        try box.encode(emoji, forKey: .emoji)
        try box.encode(words, forKey: .words)
    }

    init(from decoder: Decoder) throws {
        let box = try decoder.container(keyedBy: Key.self)
        func check(_ isRight: Bool) throws {
            guard isRight else { throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "not a ledger")) }
        }
        try check(box.decode(Int.self, forKey: .version) == Self.version)
        chats = try box.decode([Chat].self, forKey: .chats)
        strings = try box.decode([String].self, forKey: .strings)
        emoji = try box.decode([UInt32].self, forKey: .emoji)
        words = try box.decode([UInt32].self, forKey: .words)
        places = Dictionary(zip(strings, 0...)) { a, _ in a }
        chatPlaces = Dictionary(zip(chats.map { Chat(name: $0.name, key: $0.key, isGroup: $0.isGroup) }, 0...)) { a, _ in a }
        let n = try box.decode([Int64].self, forKey: .rows)
        try check(n.count.isMultiple(of: 9))
        var emojiEnd: Int64 = 0, wordsEnd: Int64 = 0
        for i in stride(from: 0, to: n.count, by: 9) {
            emojiEnd += n[i + 5]
            wordsEnd += n[i + 6]
            // A damaged file must not bring the app down later
            try check(chats.indices.contains(Int(n[i + 2])) && strings.indices.contains(Int(n[i + 3])) && strings.indices.contains(Int(n[i + 4]))
                      && n[i + 5] >= 0 && n[i + 6] >= 0 && emojiEnd <= emoji.count && wordsEnd <= words.count)
            rows.append(Row(at: n[i], mark: n[i + 1], chat: UInt32(n[i + 2]), sender: UInt32(n[i + 3]), service: UInt32(n[i + 4]),
                            emojiEnd: UInt32(emojiEnd), wordsEnd: UInt32(wordsEnd), count: UInt16(clamping: n[i + 7]),
                            side: Side(rawValue: UInt8(clamping: n[i + 8] >> 1)) ?? .unknown, hasText: n[i + 8] & 1 == 1))
        }
        try check(strings.count >= 2 && emoji.allSatisfy { $0 < strings.count } && words.allSatisfy { $0 >> 1 < strings.count }
                  && chats.allSatisfy { max($0.name, $0.key, $0.members.max() ?? 0) < strings.count })
    }
}
