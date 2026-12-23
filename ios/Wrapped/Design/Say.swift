import Foundation

/// Numbers, dates and durations in words. The story is in English, so these do not follow the language of the phone. They
/// mirror the helpers of report.py and story/words.py: the phone and the web page say the same thing.
enum Say {
    private static let english = Locale(identifier: "en_US")
    static let months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    static let weekdays = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

    /// "1,204"
    static func int(_ n: Int) -> String { n.formatted(.number.locale(english)) }
    static func int(_ x: Double) -> String { int(Int(x.rounded(.toNearestOrEven))) }

    /// "message" for exactly one, "messages" for anything else.
    static func plural(_ n: Int, _ one: String, _ many: String? = nil) -> String { n == 1 ? one : many ?? one + "s" }

    /// "1 message", "1,204 messages"
    static func count(_ n: Int, _ one: String, _ many: String? = nil) -> String { "\(int(n)) \(plural(n, one, many))" }

    /// One decimal, without a useless ".0": "13.9", "2".
    static func tenth(_ x: Double) -> String {
        let text = String(format: "%.1f", x)
        return text.hasSuffix(".0") ? String(text.dropLast(2)) : text
    }

    /// "980", "1.2k", "14k", "3M"
    static func compact(_ n: Int) -> String {
        for (size, letter) in [(1_000_000_000.0, "B"), (1_000_000, "M"), (1_000, "k")] where Double(abs(n)) >= size {
            let part = Double(n) / size
            return (abs(part) >= 100 ? String(format: "%.0f", part) : tenth(part)) + letter
        }
        return "\(n)"
    }

    /// A share (0 to 1): "36%", "4.8%"
    static func percent(_ share: Double) -> String {
        let p = share * 100
        return String(format: abs(p) < 10 ? "%.1f%%" : "%.0f%%", p)
    }

    /// A share in round words: never 0% for something, never 100% for less than everything.
    static func roundPercent(_ share: Double) -> String {
        if share > 0, share < 0.01 { return "under 1%" }
        if share > 0.99, share < 1 { return "over 99%" }
        return String(format: "%.0f%%", share * 100)
    }

    /// 21 -> ("9", "PM")
    static func hour(_ h: Int) -> (number: String, half: String) {
        let hour = ((h % 24) + 24) % 24
        return ("\(hour % 12 == 0 ? 12 : hour % 12)", hour < 12 ? "AM" : "PM")
    }

    static func hourText(_ h: Int) -> String { "\(hour(h).number) \(hour(h).half)" }

    static func shortMonth(_ month: Int) -> String { String(months[month - 1].prefix(3)) }

    /// "Dec 20"
    static func monthDay(_ d: Day) -> String { "\(shortMonth(d.month)) \(d.day)" }
    /// "Dec 2026"
    static func month(_ d: Day) -> String { "\(shortMonth(d.month)) \(d.year)" }
    /// "Dec 20, 2026"
    static func date(_ d: Day) -> String { "\(monthDay(d)), \(d.year)" }
    /// "Saturday"
    static func weekday(_ d: Day) -> String { weekdays[d.weekday] }

    /// A duration as number and unit: 22 -> ("22", "sec"), 150 -> ("2.5", "min"), 5400 -> ("1.5", "hours").
    /// Fine enough that the gap between two of them still adds up on the card.
    static func span(_ seconds: Double) -> (number: String, unit: String) {
        switch seconds {
        case ..<120: return ("\(max(1, Int(seconds.rounded(.toNearestOrEven))))", "sec")
        case ..<600: return (tenth(seconds / 60), "min")
        case ..<5400: return ("\(Int((seconds / 60).rounded(.toNearestOrEven)))", "min")
        case ..<172_800: return (tenth(seconds / 3600), "hours")
        default: return (String(format: "%.0f", seconds / 86_400), "days")
        }
    }

    /// "36 seconds", "1 minute"
    static func spanWords(_ seconds: Double) -> String {
        let (number, unit) = span(seconds)
        let word = ["sec": "second", "min": "minute", "hours": "hour", "days": "day"][unit] ?? unit
        return "\(number) \(word)\(number == "1" ? "" : "s")"
    }

    /// Keeps "one-on-one" in one piece: lines may break at its hyphens otherwise.
    static func whole(_ text: String) -> String { text.replacingOccurrences(of: "one-on-one", with: "one\u{2011}on\u{2011}one") }
}

extension Story {
    /// "Jan 1 to Dec 20" for a year, "Mar 2018 to Dec 20, 2026" for a whole history.
    var span: String? {
        guard let a = firstDate, let b = lastDate else { return nil }
        if mode == .all || a.year != b.year {
            return "\(a.year == b.year ? Say.date(a) : Say.month(a)) to \(Say.date(b))"
        }
        return "\(Say.monthDay(a)) to \(Say.monthDay(b))"
    }

    /// "in 2026, through Dec 20" / "in 2026" / "Mar 2018 to Dec 20, 2026"
    var when: String {
        if mode == .all {
            guard let a = firstDate, let b = lastDate, a.year != b.year else { return "of all time" }
            return "\(Say.month(a)) to \(Say.date(b))"
        }
        guard let label = periodLabel, !label.isEmpty else { return "" }
        if startsLate, let a = firstDate, let b = lastDate { return "from \(Say.monthDay(a)) to \(Say.date(b))" }
        if partial, let through { return "in \(label), through \(through)" }
        return "in \(label)"
    }

    /// ", groups included" for a number about every chat, when there are groups to include.
    var groupsIncluded: String { (groups?.total ?? 0) > 0 ? ", groups included" : "" }

    func hasPhoto(_ names: String?...) -> Bool { names.contains { $0.flatMap { photos[$0] } != nil } }
    func hasPhoto(_ names: [String]) -> Bool { names.contains { photos[$0] != nil } }
}
