import Foundation

/// What has to be read, and what to ask the shortcut for next: from now back to New Year, in stretches with about as many messages as a
/// search can take. It is kept in a small file beside them, which can also be opened while the phone is locked. There is nothing of a
/// message in it.
struct ReadingPlan: Codable, Equatable, Sendable {
    /// As many as one search may find, the newest first. When it finds that many, there may be more before the oldest of them.
    static let most = 150
    /// One by one, a message takes about a third of a second.
    private static let slow = 40.0
    private static let minute: Int64 = 60_000, day = 1440 * minute

    var year: Int
    /// From the first moment of the year to the start of the reading, in milliseconds since 1970.
    var from: Int64, to: Int64
    /// Counts the starts of the shortcut. When it runs twice, the older one ends. Not from 0: somebody may delete everything and start again
    /// while the shortcut is still looking for something.
    var run = Int.random(in: 1..<1_000_000_000)
    /// Somebody left the app and wants to know when it is ready.
    var tells = false
    /// How long the next stretch is, and how many messages it should have. The more there are, the longer iOS takes for each of them: for
    /// 400 it needs 17 times as long as for 100. The first stretch is long, so that no later one has far more: iOS would ask again whether
    /// the shortcut may share that many.
    private(set) var width = 31 * day, aim = 100.0
    /// What the shortcut is looking for now.
    private(set) var asked: Range<Int64>?
    private(set) var way = Way.bodies
    /// How often the fields of `whole` lined up, and how often they did not.
    private var fits = 0, misfits = 0

    /// How the texts come over. The first way is exact, but a message without a text is left out of the list of all texts. In the second one
    /// the message itself is made a text, which is never missing. In the last one every message is put together by itself, which is slow.
    enum Way: String, Codable { case bodies = "read", whole, oneByOne = "one" }

    var span: Range<Int64> { from..<to }

    /// This year. In January the one that has just ended.
    init(now: Date = .now, zone: TimeZone = .current) {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        let today = calendar.dateComponents([.year, .month], from: now)
        year = today.month == 1 ? today.year! - 1 : today.year!
        func newYear(_ year: Int) -> Int64 { Int64(calendar.date(from: DateComponents(year: year, month: 1, day: 1))!.timeIntervalSince1970) * 1000 }
        from = newYear(year)
        to = min(newYear(year + 1), (Int64(now.timeIntervalSince1970) / 60 + 1) * Self.minute)
    }

    /// The next stretch. `missing` is what was not read yet, newest first. nil: that was all.
    mutating func next(_ missing: [Range<Int64>]) -> Range<Int64>? {
        asked = missing.first.map { gap in
            // Whole minutes, in case the search does not look at seconds
            max(gap.lowerBound, (gap.upperBound - width) / Self.minute * Self.minute)..<gap.upperBound
        }
        return asked
    }

    /// False when it is about a minute already: then that has to do.
    var canBeShorter: Bool { asked != nil && width > Self.minute }

    /// What was asked for is there, or the part of it in `span`. `count`: what the search found.
    mutating func isThere(_ span: Range<Int64>, count: Int) {
        aim = min(aim * 1.25, way == .oneByOne ? Self.slow : 100)
        // A stretch that was only so short because everything before it is there already says nothing about the next one
        let wasShort = span == asked && span.upperBound - span.lowerBound < width
        change(max(wasShort ? Double(width) : 0, Double(span.upperBound - span.lowerBound) * min(4, max(0.25, aim / Double(max(count, 1))))))
        switch way {
        case .bodies: break
        case .whole: fits += 1
        // Now and then a stretch does not line up. When none ever does, it is no use to try
        case .oneByOne: if fits > 0 || misfits < 3 { way = .whole }
        }
    }

    /// There may be more, and nobody knows where.
    mutating func wasTooMuch() {
        guard let span = asked else { return }
        change(Double(span.upperBound - span.lowerBound) / 3)
    }

    /// The fields did not line up. The same again, in the next way.
    mutating func didNotFit(count: Int) {
        guard let span = asked else { return }
        if way == .whole { misfits += 1 }
        way = way == .bodies ? .whole : .oneByOne
        change(Double(span.upperBound - span.lowerBound) * (way == .oneByOne ? min(1, Self.slow / Double(max(count, 1))) : 1))
    }

    private mutating func change(_ width: Double) {
        self.width = min(31 * Self.day, max(Self.minute, Int64(width)))
        asked = nil
    }

    /// Called when the shortcut starts. `fresh`: the plan somebody would get who starts now. When it was stopped in the middle of a stretch, the
    /// next ones are smaller.
    mutating func begin(_ fresh: ReadingPlan) {
        run += 1
        // What came since the first start belongs to it, too. In another year: up to the end of the old one
        let end = fresh.year == year ? fresh.to : fresh.from
        if end - to > 60 * Self.minute { to = end }
        guard let span = asked else { return }
        aim = max(30, aim / 2)
        width = max(Self.minute, (span.upperBound - span.lowerBound) / 2)
        asked = nil
    }
}

extension ReadingPlan {
    static func load(_ folder: URL) -> ReadingPlan? {
        (try? Data(contentsOf: folder.appending(path: "plan"))).flatMap { try? JSONDecoder().decode(ReadingPlan.self, from: $0) }
    }

    func save(_ folder: URL) throws {
        try FileManager.default.makePrivateFolder(folder)
        try JSONEncoder().encode(self).write(to: folder.appending(path: "plan"), options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }
}
