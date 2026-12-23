import Foundation

/// Messages after all decisions: whose they are, in which chat, and that they count.
struct Sorted: Sendable, Equatable {
    struct Item: Sendable, Equatable {
        var at: Int64
        /// Days since January 1, 1970 where the phone is, and the hour there.
        var day: Int
        var hour: Int
        var isFromMe: Bool
        /// In `people`. One-on-one: the other person. In a group: who wrote it, nil for you and for somebody without a name.
        var person: Int?
        /// In `groups`. nil: one-on-one.
        var group: Int?
        /// In the ledger.
        var row: Int
    }

    struct Group: Sendable, Equatable {
        var name: String
        /// False: the name is made of its people. nil: not known.
        var isNamed: Bool?
        /// Without you. nil: not known.
        var members: Int?
    }

    /// Oldest first.
    var items: [Item] = []
    var people: [String] = []
    var groups: [Group] = []
}

/// Decides which chats count and what they are called, like contacts.py does on the Mac. There, the database says who sent a message
/// and what a group is. Where the phone does not say it, it follows from the names. This runs again for every story: the more has been
/// read, the surer it gets.
struct Sorter {
    private let ledger: Ledger
    /// Of the ledger, without what lies in the future.
    private let rows: [Int]
    /// Your own name, when your texts carry it.
    private var you: UInt32?
    /// For every string whether it is a number or an email: that is no name, whoever it belongs to.
    private let isNumber: [Bool]
    /// For every chat: who else writes in it, and whether somebody without a name does.
    private var others: [Set<UInt32>], strangers: [Bool]

    static func sort(_ ledger: Ledger, zone: TimeZone, now: Int64) -> Sorted {
        Sorter(ledger, now: now).sorted(zone: zone)
    }

    private init(_ ledger: Ledger, now: Int64) {
        self.ledger = ledger
        rows = ledger.rows.indices.filter { ledger.rows[$0].at <= now }
        isNumber = ledger.strings.map(Self.isNumber)
        others = Array(repeating: [], count: ledger.chats.count)
        strangers = Array(repeating: false, count: ledger.chats.count)
        you = Self.you(in: ledger, rows).flatMap { $0 == 0 ? nil : $0 }
        for row in rows.map({ ledger.rows[$0] }) where side(of: row) == .received {
            if hasName(row) { others[Int(row.chat)].insert(row.sender) } else { strangers[Int(row.chat)] = true }
        }
    }

    // MARK: Whose message, which chat

    /// In a chat called Ana with texts from Ana and from one other name, the other name is you. The same goes for the only name in a chat that
    /// is called by a number. The name for which that is true in most chats wins. 0: your texts have no name, because you have no card of your
    /// own in Contacts. nil: no chat says it.
    private static func you(in ledger: Ledger, _ rows: [Int]) -> UInt32? {
        var writers = Array(repeating: Set<UInt32>(), count: ledger.chats.count), texts: [UInt32: Int] = [:]
        for row in rows.map({ ledger.rows[$0] }) where row.side == .unknown {
            let name = isNumber(ledger.strings[Int(row.sender)]) ? 0 : row.sender
            writers[Int(row.chat)].insert(name)
            texts[name, default: 0] += 1
        }
        var votes: [UInt32: Int] = [:]
        for (chat, names) in zip(ledger.chats, writers) {
            var others = names.subtracting([chat.name])
            if isNumber(ledger.strings[Int(chat.name)]) { others.remove(0) } else if !names.contains(chat.name) { continue }
            if others.count == 1 { votes[others.first!, default: 0] += 1 }
        }
        return votes.keys.max { a, b in
            if votes[a]! != votes[b]! { return votes[a]! < votes[b]! }
            if texts[a]! != texts[b]! { return texts[a]! < texts[b]! }
            return comesBefore(ledger.strings[Int(b)], ledger.strings[Int(a)])
        }
    }

    /// Whether texts of strangers in groups may count as yours: neither have a name.
    static func mayMistakeOthersForYou(_ ledger: Ledger) -> Bool {
        guard you(in: ledger, Array(ledger.rows.indices)) == 0 else { return false }
        let sorter = Sorter(ledger, now: .max)
        return ledger.rows.contains { $0.side == .unknown && $0.sender == 0 && sorter.isInGroup($0, .sent) }
    }

    private func side(of row: Ledger.Row) -> Ledger.Side {
        if row.side != .unknown { return row.side }
        if let you { return row.sender == you ? .sent : .received }
        // Without your name, your texts have none. In a chat with somebody who has no name either, nobody can tell
        return Self.isNumber(name(of: row.chat)) ? .unknown : row.sender == 0 ? .sent : .received
    }

    /// Whether the one who wrote it is in Contacts.
    private func hasName(_ row: Ledger.Row) -> Bool { row.sender != 0 && !isNumber[Int(row.sender)] }

    private func name(of chat: UInt32) -> String { ledger.strings[Int(ledger.chats[Int(chat)].name)] }

    private func isInGroup(_ row: Ledger.Row, _ side: Ledger.Side) -> Bool {
        let place = Int(row.chat), chat = ledger.chats[place]
        if let isGroup = chat.isGroup { return isGroup }
        guard others[place].contains(where: { $0 != chat.name }) || (strangers[place] && !Self.isNumber(name(of: row.chat))) else { return false }
        // A group that is called like a friend: what the friend and you write under that name goes to the friend
        return !(others[place].contains(chat.name) && (side == .sent || row.sender == chat.name))
    }

    // MARK: Which chats count

    private enum Key: Hashable { case person(String), group(UInt32) }

    private struct Chat {
        var key: Key
        var total = 0, sent = 0
        var hasName = false
        /// Texts per name. Groups only.
        var writers: [UInt32: Int] = [:]
    }

    private func sorted(zone: TimeZone) -> Sorted {
        // What each chat is as a person and as a group, worked out once
        let persons = ledger.chats.map { chat -> Key in
            let name = ledger.strings[Int(chat.name)]
            return .person(Self.isNumber(name) ? digits(of: name) ?? name.lowercased() : name)
        }
        var chats: [Chat] = [], places: [Key: Int] = [:]
        var found: [(row: Int, chat: Int, isFromMe: Bool)] = []
        for i in withoutCopies(rows) {
            let row = ledger.rows[i], side = side(of: row)
            guard side != .unknown else { continue }
            let key = isInGroup(row, side) ? .group(row.chat) : persons[Int(row.chat)]
            let place = places[key] ?? chats.count
            if place == chats.count {
                places[key] = place
                chats.append(Chat(key: key))
            }
            chats[place].total += 1
            if side == .sent {
                chats[place].sent += 1
            } else if hasName(row) {
                chats[place].hasName = true
                if case .group = key { chats[place].writers[row.sender, default: 0] += 1 }
            }
            found.append((i, place, side == .sent))
        }

        var result = Sorted(), persona: [String: Int] = [:]
        func person(_ name: String) -> Int {
            if let place = persona[name] { return place }
            persona[name] = result.people.count
            result.people.append(name)
            return result.people.count - 1
        }
        let names = names(of: chats)
        let placesOut = chats.indices.map { i -> (person: Int?, group: Int?) in
            guard let name = names[i] else { return (nil, nil) }
            guard case .group(let place) = chats[i].key else { return (person(name), nil) }
            let chat = ledger.chats[Int(place)]
            result.groups.append(.init(name: name, isNamed: chat.isGroup == nil ? nil : name == ledger.strings[Int(chat.name)],
                                       members: chat.strangers.map { $0 + chat.members.count }))
            return (nil, result.groups.count - 1)
        }
        var clock = LocalTime(zone)
        for (i, chat, isFromMe) in found {
            let row = ledger.rows[i], (other, group) = placesOut[chat]
            guard other != nil || group != nil else { continue }
            let (day, hour) = clock.day(row.at)
            let writer = group == nil || isFromMe || !hasName(row) ? other : person(ledger.strings[Int(row.sender)])
            result.items.append(.init(at: row.at, day: day, hour: hour, isFromMe: isFromMe, person: writer, group: group, row: i))
        }
        return result
    }

    /// Oldest first, without second copies. When a message does not arrive, the phone sends it again by RCS or SMS, up to an hour later. In
    /// the other direction only copies that come together are left out.
    private func withoutCopies(_ rows: [Int]) -> [Int] {
        struct Text: Hashable { var chat: UInt32, sender: UInt32, mark: Int64, side: Ledger.Side }
        let all = ledger.rows, order = rows.sorted { (all[$0].at, $0) < (all[$1].at, $1) }
        let rank = ledger.strings.map { ["imessage": 2, "imessagelite": 2, "rcs": 1][$0.lowercased()] ?? 0 }
        var kept: [Text: (at: Int64, service: UInt32)] = [:]
        return order.filter { i in
            let row = all[i]
            guard row.mark != 0 else { return true }
            let text = Text(chat: ledger.chats[Int(row.chat)].name, sender: row.sender, mark: row.mark, side: row.side)
            if let before = kept[text], before.service != row.service,
               row.at - before.at < (rank[Int(row.service)] < rank[Int(before.service)] ? 3_600_000 : 120_000) { return false }
            kept[text] = (row.at, row.service)
            return true
        }
    }

    /// The name of every chat that counts. A person counts when at least 5% of the messages go each way. Without a name in Contacts it has
    /// to look like a person, too. A group counts when you wrote in it, or somebody in it has a name.
    private func names(of chats: [Chat]) -> [String?] {
        var names = [String?](repeating: nil, count: chats.count), oneSided: [Int] = [], used: [String: Int] = [:]
        for i in chats.indices.sorted(by: { (chats[$1].total, $0) < (chats[$0].total, $1) }) {
            let chat = chats[i], fewest = min(chat.sent, chat.total - chat.sent), bothWays = Double(fewest) >= 0.05 * Double(chat.total)
            switch chat.key {
            case .group(let place):
                if chat.sent > 0 || chat.hasName || !ledger.chats[Int(place)].members.isEmpty { names[i] = groupName(chat, ledger.chats[Int(place)]) }
            case .person(""): break
            case .person(let name) where !Self.isNumber(name):
                if bothWays { names[i] = name } else { oneSided.append(i) }
            case .person(let number):
                guard bothWays, fewest >= 3, number.contains("@") ? !number.hasSuffix("rbm.goog") : (digits(of: number)?.count ?? 0) > 6 else { continue }
                let label = number.contains("@") ? "Unsaved email" : "Unsaved ·\(number.suffix(4))"
                used[label, default: 0] += 1
                names[i] = used[label] == 1 ? label : "\(label) (\(used[label]!))"
            }
        }
        // Nobody ever answered anybody: better than no story
        if names.allSatisfy({ $0 == nil }) {
            for i in oneSided { if case .person(let name) = chats[i].key { names[i] = name } }
        }
        return names
    }

    /// A group without a name of its own is called after its people. A number or an email is never shown.
    private func groupName(_ chat: Chat, _ group: Ledger.Chat) -> String {
        let name = ledger.strings[Int(group.name)]
        if !name.isEmpty, !Self.isPrivate(name) { return name }
        let people = Set(group.members).union(chat.writers.keys)
        let size = max(people.count, group.members.count + (group.strangers ?? 0))
        let most = people.map { (name: ledger.strings[Int($0)], texts: chat.writers[$0] ?? 0) }
            .sorted { $0.texts != $1.texts ? $0.texts > $1.texts : comesBefore($0.name, $1.name) }.prefix(3).map(\.name)
        guard !most.isEmpty else { return "Unsaved group" + (size > 1 ? " · \(size) people" : "") }
        let short = most.map { String($0.split(separator: " ").first ?? Substring($0)) }
        return (Set(short).count < short.count ? most : short).joined(separator: ", ") + (size > most.count ? " + \(size - most.count) more" : "")
    }

    // MARK: Numbers and emails

    /// The name of a chat with somebody who is not in Contacts.
    private static func isNumber(_ name: String) -> Bool {
        (name.contains("@") && name.wholeMatch(of: /\S+@\S+\.\S+/) != nil) || name.hasPrefix("urn:") || (!name.isEmpty && name.unicodeScalars.allSatisfy { ("0"..."9").contains($0) || "+ ().-\u{A0}".unicodeScalars.contains($0) })
    }

    /// One spelling for a number: without the 1 of the US and the 00 that dials abroad. nil: not a number.
    private func digits(of name: String) -> String? {
        guard !name.contains("@"), !name.hasPrefix("urn:") else { return nil }
        var digits = name.unicodeScalars.filter { ("0"..."9").contains($0) }.map(Character.init)
        if digits.starts(with: "00") { digits.removeFirst(2) }
        if digits.count == 11, digits.first == "1" { digits.removeFirst() }
        return digits.isEmpty ? nil : String(digits)
    }

    private static func isPrivate(_ name: String) -> Bool {
        name.contains(/\S+@\S+\.\S+/) || name.contains(/\+\d(?:[\s().\-]*\d){6,}|\d{9,}|\b\d{3}\)?[\s.\-]*\d{3}[\s.\-]\d{4}\b/)
    }
}

/// Day and hour where the phone is. Calendar would take a second for a hundred thousand messages.
struct LocalTime {
    private let zone: TimeZone
    private var quarter = Int64.min, offset: Int64 = 0

    init(_ zone: TimeZone) { self.zone = zone }

    mutating func day(_ milliseconds: Int64) -> (day: Int, hour: Int) {
        let second = Int64((Double(milliseconds) / 1000).rounded(.down))
        // Clocks are only ever changed at a full quarter of an hour
        if second / 900 != quarter {
            quarter = second / 900
            offset = Int64(zone.secondsFromGMT(for: Date(timeIntervalSince1970: Double(second))))
        }
        let local = second + offset, day = Int((Double(local) / 86_400).rounded(.down))
        return (day, Int(local - Int64(day) * 86_400) / 3600)
    }
}
