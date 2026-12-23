import CryptoKit
import Foundation

/// Counts the story from sorted messages: every number of story/data.py, in the same way, so that a phone and a Mac with the same
/// history tell the same story. ios/WrappedTests/CountingTests.swift compares the two.
///
/// Everything about a person comes from one-on-one chats only.
struct StoryCounter {
    let ledger: Ledger
    let people: [String], groups: [Sorted.Group]
    /// Every message there is, and those of the period.
    let ever: [Sorted.Item], all: [Sorted.Item]
    let direct: [Sorted.Item], inGroups: [Sorted.Item]
    /// nil: everything there is.
    let year: Int?
    let first: Day, last: Day, days: Int

    /// nil when nothing in the period counts.
    init?(_ sorted: Sorted, _ ledger: Ledger, year: Int?) {
        let span = year.map { Day($0, 1, 1).number..<Day($0 + 1, 1, 1).number }
        let all = span.map { span in sorted.items.filter { span.contains($0.day) } } ?? sorted.items
        guard let first = all.first?.day, let last = all.last?.day else { return nil }
        (self.ledger, self.year, self.all) = (ledger, year, all)
        (people, groups, ever) = (sorted.people, sorted.groups, sorted.items)
        direct = all.filter { $0.group == nil }
        inGroups = all.filter { $0.group != nil }
        (self.first, self.last, days) = (Day(number: first), Day(number: last), last - first + 1)
    }

    static let months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    /// `vocabulary`: nil leaves the sayings out, which take the longest.
    func story(_ vocabulary: Vocabulary?) -> Story {
        var story = Story()
        story.mode = year == nil ? .all : .year
        story.year = year
        story.periodLabel = year.map(String.init) ?? (first.year == last.year ? "\(last.year)" : "\(first.year)–\(last.year)")
        story.through = "\(Self.months[last.month - 1]) \(last.day)"
        story.partial = (last.month, last.day) != (12, 31) && (year == nil || ever.last!.day <= last.number)
        story.startsLate = year != nil && ever.first!.day >= first.number && (first.month, first.day) > (1, 31)
        story.firstDate = first
        story.lastDate = last
        story.daysInRange = days
        story.total = all.count
        story.sent = all.count(where: \.isFromMe)
        story.received = all.count { !$0.isFromMe }
        story.averagePerDay = rounded(Double(all.count) / Double(days), 1)
        story.wordsSent = all.reduce(0) { $1.isFromMe ? $0 + Int(ledger.rows[$1.row].count) : $0 }

        let ranking = ranking
        story.direct = .init(total: direct.count, sent: direct.count(where: \.isFromMe), received: direct.count { !$0.isFromMe }, people: ranking.count)
        story.topPeople = ranking.prefix(5).map { .init(name: shown($0.person), total: $0.total, share: share($0.total)) }
        story.numberOne = ranking.first.map { .init(name: shown($0.person), total: $0.total, share: share($0.total), perDay: rounded(Double($0.total) / Double(days), 1)) }
        story.guess = guess(ranking)
        let leaders = leaders
        story.periods = leaders.isEmpty ? nil : .init(unit: year == nil ? "year" : "month", items: leaders.map { .init(label: $0.label, name: shown($0.person), count: $0.total) })
        story.newcomer = newcomer
        story.streak = streak
        story.groups = groupChats
        story.busiestDay = busiestDay
        story.clock = clock
        let replies = Replies(direct, people: people.count)
        story.reply = replies.story { shown($0) }
        story.emoji = emoji
        if let vocabulary { story.phrases = Sayings(self, vocabulary).story }
        story.persona = Persona.pick(self, story, ranking: ranking, timesAtTop: leaders.count { $0.person == ranking.first?.person }, replies: replies)
        return story
    }

    /// An email address is never shown.
    func shown(_ person: Int) -> String {
        let name = people[person]
        return name.contains(/[^\s@]+@[^\s@]+\.[^\s@]+/) ? "Unsaved contact" : name
    }

    private func share(_ n: Int) -> Double { rounded(Double(n) / Double(direct.count), 3) }

    // MARK: People

    struct Rank {
        var person: Int
        var total = 0
    }

    /// Everybody you texted one-on-one, most messages first.
    private var ranking: [Rank] {
        var totals = Array(repeating: 0, count: people.count)
        for item in direct { totals[item.person!] += 1 }
        return totals.indices.filter { totals[$0] > 0 }.map { Rank(person: $0, total: totals[$0]) }.sorted(by: isBefore)
    }

    private func isBefore(_ a: Rank, _ b: Rank) -> Bool {
        a.total != b.total ? a.total > b.total : comesBefore(people[a.person], people[b.person])
    }

    /// Number one and three of the next five, in an order that is always the same for the same names.
    private func guess(_ ranking: [Rank]) -> Story.Guess? {
        guard let answer = ranking.first.map({ shown($0.person) }) else { return nil }
        func hash(_ parts: String...) -> String { Insecure.MD5.hash(data: Data(parts.joined(separator: "|").utf8)).map { String(format: "%02x", $0) }.joined() }
        let seed = year.map(String.init) ?? "all"
        var others: [String] = []
        for name in ranking.dropFirst().prefix(5).map({ shown($0.person) }) where name != answer && !others.contains(name) { others.append(name) }
        guard !others.isEmpty else { return nil }
        let options = [answer] + others.sorted { hash("pick", seed, $0) < hash("pick", seed, $1) }.prefix(3)
        return .init(options: options.sorted { hash("order", seed, answer, $0) < hash("order", seed, answer, $1) }, answer: answer)
    }

    /// Who had the most messages in every month, or in every year. A month without a message is not there.
    private var leaders: [(label: String, person: Int, total: Int)] {
        var totals: [Int: [Int: Int]] = [:]
        for item in direct {
            let day = Day(number: item.day)
            totals[year == nil ? day.year : day.month, default: [:]][item.person!, default: 0] += 1
        }
        return totals.sorted { $0.key < $1.key }.map { unit, people in
            let best = people.map { Rank(person: $0.key, total: $0.value) }.min(by: isBefore)!
            return (year == nil ? "\(unit)" : Self.months[unit - 1], best.person, best.total)
        }
    }

    /// Somebody with almost no messages before this year and many now. Needs the messages of last year, too.
    private var newcomer: Story.Newcomer? {
        struct Person { var now = 0, first = Int.max, latest = 0, before = 0, lastYear = 0, ever = 0 }
        let past = ever.filter { $0.group == nil }, thisYear = year ?? last.year
        let start = Day(thisYear, 1, 1).number, startBefore = Day(thisYear - 1, 1, 1).number
        guard let oldest = past.first?.day, oldest <= startBefore + 31 else { return nil }
        var found = Array(repeating: Person(), count: people.count)
        for item in past {
            let person = item.person!
            if item.day >= start {
                guard item.day < Day(thisYear + 1, 1, 1).number else { continue }
                found[person].now += 1
                found[person].first = min(found[person].first, item.day)
                found[person].latest = max(found[person].latest, item.day)
            } else {
                found[person].ever += 1
                guard item.day >= startBefore else { continue }
                found[person].lastYear += 1
                let day = Day(number: item.day)
                if (day.month, day.day) <= (last.month, last.day) { found[person].before += 1 }
            }
        }
        // An old friend who comes back is not new, and neither is somebody who is gone again
        let fits = found.indices.filter {
            let p = found[$0]
            return p.now >= 300 && Double(p.before) <= min(20, Double(p.now) * 0.02) && p.ever <= 20 && p.latest >= last.number - 45 && !people[$0].contains("@")
        }
        guard let who = fits.map({ Rank(person: $0, total: found[$0].now) }).min(by: isBefore)?.person else { return nil }
        let p = found[who]
        // Nothing until this day of last year, but something after it: then that is what counts, not a zero
        let later = p.before == 0 ? p.lastYear : 0, since = p.ever == 0 ? last.number - p.first + 1 : nil
        return .init(name: shown(who), before: later > 0 ? later : p.before, now: p.now, firstDate: since.map { _ in Day(number: p.first) },
                     perDay: since.map { rounded(Double(p.now) / Double($0), 1) }, beforeLabel: "\(thisYear - 1)", nowLabel: "\(thisYear)",
                     beforeInGroups: ever.count { $0.group != nil && !$0.isFromMe && $0.person == who && (startBefore..<start).contains($0.day) },
                     comparableNote: later > 0 ? nil : "Jan 1–\(Self.months[last.month - 1]) \(last.day) of each year")
    }

    /// The most days in a row on which both of you wrote.
    private var streak: Story.Streak? {
        var today: [Int: (day: Int, sides: Int)] = [:], run: [Int: (days: Int, end: Int)] = [:]
        var best: (person: Int, days: Int, end: Int)?
        for item in direct {
            let person = item.person!, side = item.isFromMe ? 1 : 2
            var now = today[person] ?? (item.day, 0)
            if now.day != item.day { now = (item.day, 0) }
            if now.sides | side == 3, now.sides != 3 {
                let old = run[person]
                let days = old.map { $0.end == item.day - 1 ? $0.days + 1 : 1 } ?? 1
                run[person] = (days, item.day)
                // Equally long: the earlier one of one person, the first name of two
                if best == nil || days > best!.days || (days == best!.days && person != best!.person && comesBefore(people[person], people[best!.person])) {
                    best = (person, days, item.day)
                }
            }
            now.sides |= side
            today[person] = now
        }
        return best.map { .init(name: shown($0.person), days: $0.days, start: Day(number: $0.end - $0.days + 1), end: Day(number: $0.end),
                                ongoing: ever.last!.day - $0.end <= 1) }
    }

    // MARK: Groups

    private var groupChats: Story.Groups? {
        guard !inGroups.isEmpty else { return nil }
        var totals = Array(repeating: (all: 0, sent: 0), count: groups.count), talkers: [Int: (total: Int, groups: Set<Int>)] = [:]
        for item in inGroups {
            totals[item.group!].all += 1
            if item.isFromMe {
                totals[item.group!].sent += 1
            } else if let person = item.person {
                talkers[person, default: (0, [])].total += 1
                talkers[person]!.groups.insert(item.group!)
            }
        }
        let top = totals.indices.filter { totals[$0].all > 0 }.sorted { a, b in
            if totals[a].all != totals[b].all { return totals[a].all > totals[b].all }
            return groups[a].name != groups[b].name ? comesBefore(groups[a].name, groups[b].name) : a < b
        }
        let talker = talkers.map { Rank(person: $0.key, total: $0.value.total) }.min(by: isBefore)
        return .init(total: inGroups.count, sent: inGroups.count(where: \.isFromMe), received: inGroups.count { !$0.isFromMe }, count: top.count,
                     top: top.prefix(5).map { .init(name: groups[$0].name.trimmingCharacters(in: .whitespacesAndNewlines), named: groups[$0].isNamed,
                                                    total: totals[$0].all, sent: totals[$0].sent, members: groups[$0].members) },
                     topTalker: talker.map { .init(name: shown($0.person), count: $0.total, chats: talkers[$0.person]!.groups.count) })
    }

    // MARK: Days and hours

    /// The day with the most messages, and the biggest chat of it.
    private var busiestDay: Story.BusiestDay? {
        var totals: [Int: Int] = [:]
        for item in all { totals[item.day, default: 0] += 1 }
        let day = totals.min { $0.value != $1.value ? $0.value > $1.value : $0.key < $1.key }!.key
        let items = all.filter { $0.day == day }
        var persons: [Int: Int] = [:], chats: [Int: Int] = [:]
        for item in items {
            if let group = item.group { chats[group, default: 0] += 1 } else { persons[item.person!, default: 0] += 1 }
        }
        let person = persons.map { Rank(person: $0.key, total: $0.value) }.min(by: isBefore)
        let chat = chats.min { $0.value != $1.value ? $0.value > $1.value : comesBefore(groups[$0.key].name, groups[$1.key].name) }
        let isGroup = (chat?.value ?? 0) > (person?.total ?? 0)
        return .init(date: Day(number: day), count: items.count, directCount: items.count { $0.group == nil }, groupCount: items.count { $0.group != nil },
                     topKind: isGroup ? "group" : "person", topName: isGroup ? groups[chat!.key].name : person.map { shown($0.person) },
                     topCount: isGroup ? chat!.value : person?.total, timesAverage: rounded(Double(items.count * days) / Double(all.count), 1))
    }

    private var clock: Story.Clock {
        var hours = Array(repeating: 0, count: 24)
        for item in all { hours[item.hour] += 1 }
        return .init(hours: hours, peakHour: hours.firstIndex(of: hours.max()!),
                     lateNightShare: rounded(rounded(Double(hours[..<4].reduce(0, +)) / Double(all.count), 4), 3))
    }

    // MARK: Emoji

    /// Your emoji, by the number of texts they are in: one text with 200 of the same is a joke, not a habit.
    private var emoji: Story.Emoji? {
        var uses: [UInt32: Int] = [:], texts: [UInt32: Int] = [:]
        for item in all where item.isFromMe {
            let found = ledger.emoji(of: item.row)
            for e in found { uses[e, default: 0] += 1 }
            for e in Set(found) { texts[e, default: 0] += 1 }
        }
        guard !uses.isEmpty else { return nil }
        let top = texts.keys.sorted { a, b in
            if texts[a]! != texts[b]! { return texts[a]! > texts[b]! }
            return uses[a]! != uses[b]! ? uses[a]! > uses[b]! : comesBefore(ledger.strings[Int(a)], ledger.strings[Int(b)])
        }
        return .init(top: top.prefix(5).map { .init(e: ledger.strings[Int($0)], n: texts[$0]!) }, unit: "texts", total: uses.values.reduce(0, +), distinct: uses.count,
                     scope: "sent")
    }
}

/// How long you and the others take to answer. A reply is a message after one from the other side, less than a day later.
struct Replies {
    /// In minutes. By person: yours only.
    private(set) var yours: [Double] = [], theirs: [Double] = [], byPerson: [Int: [Double]] = [:]
    private let people: Int

    init(_ direct: [Sorted.Item], people: Int) {
        self.people = people
        var before: [Int: Sorted.Item] = [:]
        for item in direct {
            let person = item.person!
            if let last = before[person], last.isFromMe != item.isFromMe, item.at > last.at, item.at - last.at < 86_400_000 {
                let minutes = Double(item.at - last.at) / 1000 / 60
                if item.isFromMe {
                    yours.append(minutes)
                    byPerson[person, default: []].append(minutes)
                } else {
                    theirs.append(minutes)
                }
            }
            before[person] = item
        }
    }

    func story(_ name: (Int) -> String) -> Story.Reply? {
        guard !yours.isEmpty || !theirs.isEmpty else { return nil }
        // Enough replies to mean something
        let regulars = byPerson.filter { Double($0.value.count) >= max(30, 0.005 * Double(yours.count)) }
        let fastest = regulars.map { (name: name($0.key), minutes: Self.median($0.value)!, count: $0.value.count) }.min { a, b in
            if a.minutes != b.minutes { return a.minutes < b.minutes }
            return a.count != b.count ? a.count > b.count : comesBefore(a.name, b.name)
        }
        return .init(youSec: Self.median(yours).map(seconds), themSec: Self.median(theirs).map(seconds), youN: yours.count, themN: theirs.count,
                     fastest: fastest.map { .init(name: $0.name, sec: seconds($0.minutes)) })
    }

    /// Half up, so that "within 30 seconds" stays true.
    private func seconds(_ minutes: Double) -> Double { (minutes * 60 + 0.5).rounded(.down) }

    private static func median(_ values: [Double]) -> Double? {
        let sorted = values.sorted(), n = sorted.count
        return n == 0 ? nil : n.isMultiple(of: 2) ? (sorted[n / 2 - 1] + sorted[n / 2]) / 2 : sorted[n / 2]
    }
}

/// Like Python: the decimal nearest to the exact value. 0.15 is a little less than that, and becomes 0.1.
func rounded(_ x: Double, _ places: Int) -> Double { Double(String(format: "%.\(places)f", x))! }
