import Foundation

/// One of eleven texting types: `_persona` of story/data.py. Ten habits are measured against a yardstick each (0) and an "all in" value (1). The
/// highest score wins. The evidence only repeats numbers that were counted.
enum Persona {
    private enum Habit: String, CaseIterable {
        case rapid, nightowl, group, butterfly, onechat, novelist, brief, emoji, regular, even

        /// What the rule calls it, what it looks at, the yardstick, all in, whether the steps are ratios, and its weight. Two habits are
        /// common in any busy history, so they weigh less.
        var rule: (name: String, scope: String, start: Double, full: Double, isRatio: Bool, weight: Double) {
            let sent = "the texts you sent, group chats included", direct = "your one-on-one chats"
            return switch self {
            case .rapid: ("reply speed", direct, 1, 3, true, 1)
            case .nightowl: ("late-night share", sent, 0.10, 0.40, false, 1)
            case .group: ("group chat share", sent, 0.30, 0.80, false, 1)
            case .butterfly: ("people per day", direct, 4, 12, true, 1)
            case .onechat: ("share with one person", direct, 0.20, 0.60, false, 1)
            case .novelist: ("text length", sent, 10, 30, true, 1)
            case .brief: ("short texts", sent, 5, 2, true, 1)
            case .emoji: ("emoji use", sent, 10, 100, true, 1)
            case .regular: ("days you texted", sent, 0.90, 1.0, false, 0.4)
            case .even: ("balance", direct, 0.05, 0.0, false, 0.4)
            }
        }

        func score(_ value: Double) -> Double {
            let rule = rule
            func step(_ x: Double) -> Double { rule.isRatio ? log(x) : x }
            let x = rule.isRatio ? max(value, 1e-9) : value
            return rule.weight * min(1, max(0, (step(x) - step(rule.start)) / (step(rule.full) - step(rule.start))))
        }
    }

    static func pick(_ counter: StoryCounter, _ story: Story, ranking: [StoryCounter.Rank], timesAtTop: Int, replies: Replies) -> Story.Persona? {
        guard counter.all.count >= 200 else { return nil }
        let mine = counter.all.filter(\.isFromMe), sent = mine.count, texts = mine.count { counter.ledger.rows[$0.row].hasText }
        let late = mine.count { $0.hour < 4 }, days = counter.days, direct = counter.direct.count, wrote = Set(mine.map(\.day))
        let words = story.wordsSent ?? 0, reply = (you: story.reply?.youSec.map { Int($0) }, them: story.reply?.themSec.map { Int($0) })
        var values: [Habit: Double] = [:], daysWritten = 0, record = 0
        if sent >= 50 {
            values[.nightowl] = Double(late) / Double(sent)
            values[.group] = Double(mine.count { $0.group != nil }) / Double(sent)
            if days >= 14 {
                daysWritten = wrote.count
                values[.regular] = Double(daysWritten) / Double(days)
            }
        }
        if texts >= 50 {
            values[.novelist] = Double(words) / Double(texts)
            values[.brief] = values[.novelist]
            values[.emoji] = Double(100 * (story.emoji?.total ?? 0)) / Double(texts)
        }
        if direct >= 200, let top = ranking.first {
            let share = Double(top.total) / Double(direct)
            values[.onechat] = share
            values[.even] = abs(Double(counter.direct.count(where: \.isFromMe)) / Double(direct) - 0.5)
            if let you = reply.you, let them = reply.them, you > 0, them > 0, you <= 120 { values[.rapid] = Double(them) / Double(you) }
            // With a third of all messages in one chat, "social" is the wrong word
            if share < 1.0 / 3 {
                var sides: [[Int]: Int] = [:]
                for item in counter.direct { sides[[item.day, item.person!], default: 0] |= item.isFromMe ? 1 : 2 }
                var perDay: [Int: Int] = [:]
                for (key, both) in sides where both == 3 { perDay[key[0], default: 0] += 1 }
                values[.butterfly] = Double(perDay.values.reduce(0, +)) / Double(days)
                record = perDay.values.max() ?? 0
            }
        }
        var best: (habit: Habit, score: Double)?
        for habit in Habit.allCases {
            if let value = values[habit], best == nil || habit.score(value) > best!.score { best = (habit, habit.score(value)) }
        }
        guard let best else { return nil }
        let pick = best.score < 0.15 ? nil : best.habit

        // The words, and the numbers they stand on
        let people = story.direct?.people.flatMap { $0 > 0 ? "\(count($0, "person", "people")) one-on-one" : nil }
        let wordsSent = words > 0 ? "\(count(words, "word")) sent" : nil
        let counted = daysWritten > 0 ? "You texted on \(number(daysWritten)) of \(count(days, "day"))" : nil
        let allSent = "\(count(sent, "message")) sent" + (counter.inGroups.isEmpty ? "" : " (groups included)")
        let title: String, line: String
        var evidence: [String?], yours: String?, yardstick = ""
        switch pick {
        case .rapid:
            let you = reply.you!, gaps = replies.yours.map { $0 * 60 }
            func part(within seconds: Double) -> Double { Double(gaps.count { $0 <= seconds + 1e-6 }) / Double(gaps.count) }
            title = "The Rapid Replier"
            line = "\(part(within: Double(you)) >= 0.5 ? "Half your replies land within" : "Your typical reply takes") \(you > 1 && you < 60 ? "\(you) seconds" : duration(you))."
            evidence = ["\(duration(you)) typical reply", "\(percent(part(within: 60))) of replies within a minute",
                        "\(count(gaps.count, "one-on-one reply", "one-on-one replies")) counted"]
        case .nightowl:
            yours = percent(values[.nightowl]!)
            title = "The Night Owl"
            line = "\(yours!) of the texts you send go out between midnight and 4 AM."
            evidence = ["\(count(late, "message")) sent from midnight to 4 AM", allSent, counted]
            yardstick = "10%"
        case .group:
            let written = mine.filter { $0.group != nil }
            yours = percent(values[.group]!)
            title = "The Group Chatter"
            line = "\(yours!) of the texts you send go to group chats."
            evidence = ["\(count(written.count, "message")) sent to groups",
                        "You wrote in \(number(Set(written.map(\.group)).count)) of \(count(story.groups?.count ?? 0, "group"))",
                        "\(percent(Double(written.count) / Double(counter.inGroups.count))) of the messages there are yours"]
            yardstick = "30%"
        case .butterfly:
            let value = values[.butterfly]!
            yours = String(format: "%.1f", value)
            title = "The Social Butterfly"
            line = "On an average day you go back and forth one-on-one with about \(Int((value + 0.5).rounded(.down))) different people."
            evidence = ["\(yours!), to be exact", "Your record: \(number(record)) in one day", people]
            yardstick = "4"
        case .onechat:
            let periods = story.periods?.items.count ?? 0, rest = ranking.count - 2
            yours = percent(values[.onechat]!)
            title = "The One-Chat Wonder"
            line = "\(yours!) of your one-on-one messages are in a single chat."
            evidence = [ranking.count > 1 ? "Runner-up: \(percent(Double(ranking[1].total) / Double(direct)))" : nil,
                        rest > 0 ? "\(count(rest, "other person", "other people")) \(rest == 1 ? "shares" : "share") the rest" : nil,
                        timesAtTop > 0 && periods > 1 ? "Top chat in \(timesAtTop) of \(periods) \(counter.year == nil ? "years" : "months")" : nil,
                        "\(count(ranking[0].total, "message")) in your top chat"]
            yardstick = "20%"
        case .novelist, .brief:
            yours = String(format: "%.1f words", values[.novelist]!)
            title = pick == .novelist ? "The Novelist" : "The Short and Sweet"
            line = pick == .novelist ? "You text in paragraphs." : "Few words. Message delivered."
            evidence = ["\(yours!) per text you send", wordsSent, "\(count(texts, "text")) with words"]
            yardstick = pick == .novelist ? "10 words" : "5 words"
        case .emoji:
            let value = String(format: "%.0f", values[.emoji]!), total = story.emoji?.total ?? 0, distinct = story.emoji?.distinct ?? 0
            yours = "\(value) per 100 texts"
            title = "The Emoji Artist"
            line = "Why type it when there is a tiny picture?"
            evidence = ["\(value) emoji per 100 texts you send", "\(number(total)) emoji sent", distinct > 1 ? "\(number(distinct)) different ones" : nil]
            yardstick = "10 per 100 texts"
        case .regular:
            let run = longestRun(wrote)
            yours = percent(values[.regular]!)
            title = "The Daily Regular"
            line = daysWritten < days ? "A day without a text from you is hard to find." : "Not one day without a text from you."
            evidence = [counted, run >= 7 && run < days ? "Longest run: \(number(run)) days straight" : nil, allSent, wordsSent]
            yardstick = "90%"
        case .even:
            let sent = story.direct?.sent ?? 0, part = percent(Double(sent) / Double(direct))
            yours = "\(part) sent"
            title = "The Even Exchange"
            line = "One-on-one, you give about as many texts as you get."
            evidence = ["\(number(sent)) sent", "\(number(direct - sent)) received", "\(part) of one-on-one messages are yours"]
            yardstick = "50%, give or take 5 points"
        case nil:
            title = "The All-Rounder"
            line = "A bit of everything, and no single habit takes over."
            evidence = [people, wordsSent, counted]
        }

        var rule = "We measured your habits against fixed yardsticks"
        if pick == .rapid {
            rule += ". Reply speed went furthest: \(duration(reply.you!)), against \(duration(reply.them!)) for the replies you get."
        } else if let yours, let pick {
            rule += ". Yours went furthest on \(pick.rule.name): \(yours), where our yardstick is \(yardstick)."
        } else {
            rule += " and none stood far out."
        }
        if let pick { rule += " This looks at \(pick.rule.scope)." }
        return .init(id: pick?.rawValue ?? "allrounder", title: title, line: line, evidence: Array(evidence.compactMap(\.self).prefix(3)),
                     rule: rule + " It's a playful label, not a test.", scope: pick?.rule.scope)
    }

    private static func longestRun(_ days: Set<Int>) -> Int {
        var best = 0
        for day in days where !days.contains(day - 1) {
            var end = day
            while days.contains(end + 1) { end += 1 }
            best = max(best, end - day + 1)
        }
        return best
    }

    // MARK: Words for numbers. English, like the whole story

    private static func number(_ n: Int) -> String { n.formatted(.number.locale(Locale(identifier: "en_US"))) }

    private static func count(_ n: Int, _ one: String, _ many: String? = nil) -> String { "\(number(n)) \(n == 1 ? one : many ?? one + "s")" }

    private static func duration(_ seconds: Int) -> String {
        if seconds < 60 { return "\(seconds) sec" }
        if seconds < 3600 { return "\(seconds / 60) min" + (seconds % 60 > 0 ? " \(seconds % 60) sec" : "") }
        return "\(seconds / 3600) h \(seconds % 3600 / 60) min"
    }

    private static func percent(_ share: Double) -> String {
        let p = 100 * share
        // Never 100% when it is not all of them
        if p >= 99.5, p < 100 { return String(format: "%.1f%%", min(p, 99.9)) }
        return String(format: p >= 10 ? "%.0f%%" : "%.1f%%", p)
    }
}
