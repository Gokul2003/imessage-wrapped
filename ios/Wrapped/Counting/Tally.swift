import Foundation

/// Keeps what was read of the history, and makes the story of it. Every stretch is a small file of its own, written before the next one is
/// asked for. So nothing is lost when iOS stops the app in between, and reading goes on where it was. When the story is ready, `forget`
/// deletes all of it.
///
/// The name of a file says what it covers and how many messages are in it. So the app knows how far it is while the phone is locked, when
/// the files themselves cannot be opened.
actor Tally {
    private struct Part {
        var span: Range<Int64>
        var count: Int
        var name: String { "\(span.lowerBound)-\(span.upperBound)-\(count).json" }
    }

    private let folder: URL
    private let vocabulary: Vocabulary?
    /// Oldest first. They never overlap.
    private var parts: [Part] = []
    /// Whether texts of strangers in groups may count as yours. A card of your own in Contacts helps.
    private(set) var mistakesOthersForYou = false

    init(folder: URL = .applicationSupportDirectory.appending(path: "Reading"), vocabulary: Vocabulary? = .standard) {
        (self.folder, self.vocabulary) = (folder, vocabulary)
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        for part in files.compactMap(Self.part).sorted(by: { ($0.span.lowerBound, $1.span.upperBound) < ($1.span.lowerBound, $0.span.upperBound) }) {
            if part.span.lowerBound >= parts.last?.span.upperBound ?? .min { parts.append(part) }
        }
    }

    private static func part(_ file: URL) -> Part? {
        let numbers = file.deletingPathExtension().lastPathComponent.split(separator: "-").compactMap { Int64($0) }
        guard file.pathExtension == "json", numbers.count == 3, numbers[0] < numbers[1] else { return nil }
        return Part(span: numbers[0]..<numbers[1], count: Int(numbers[2]))
    }

    /// How many messages there are so far, also those that will not count.
    var count: Int { parts.reduce(0) { $0 + $1.count } }

    // MARK: Taking in

    /// Returns when it is on the disk. A stretch that is there already changes nothing.
    func take(_ stretch: Stretch) throws {
        guard let vocabulary, !stretch.span.isEmpty, !parts.contains(where: { $0.span.overlaps(stretch.span) }) else { return }
        var ledger = Ledger()
        for message in stretch.messages where stretch.span.contains(message.at) { ledger.add(message, vocabulary: vocabulary) }
        if Sorter.mayMistakeOthersForYou(ledger) { mistakesOthersForYou = true }
        let part = Part(span: stretch.span, count: ledger.rows.count)
        try write(JSONEncoder().encode(ledger), to: folder.appending(path: part.name))
        parts.insert(part, at: parts.firstIndex { $0.span.lowerBound > part.span.lowerBound } ?? parts.count)
    }

    /// What was not read yet, newest first.
    func missing(in span: Range<Int64>) -> [Range<Int64>] {
        var missing: [Range<Int64>] = [], end = span.upperBound
        for read in parts.reversed().map(\.span) where read.overlaps(span) {
            if read.upperBound < end { missing.append(read.upperBound..<end) }
            end = min(end, read.lowerBound)
        }
        if end > span.lowerBound { missing.append(span.lowerBound..<end) }
        return missing
    }

    // MARK: Counting

    /// The story of what is there so far. nil when nothing counts yet, or not enough for a story. A damaged file is deleted, and what was
    /// in it is missing again. Throws when a file cannot be opened, for example because the phone is locked.
    func story(year: Int?, zone: TimeZone = .current, now: Date = .now) throws -> Story? {
        var ledger = Ledger()
        for part in parts {
            let file = folder.appending(path: part.name), data = try Data(contentsOf: file)
            if let read = try? JSONDecoder().decode(Ledger.self, from: data) {
                ledger.add(read)
            } else {
                try? FileManager.default.removeItem(at: file)
                parts.removeAll { $0.span == part.span }
            }
        }
        let sorted = Sorter.sort(ledger, zone: zone, now: Int64(now.timeIntervalSince1970 * 1000))
        return StoryCounter(sorted, ledger, year: year)?.story(vocabulary)
    }

    func forget() {
        try? FileManager.default.removeItem(at: folder)
        parts = []
    }

    private func write(_ data: Data, to file: URL) throws {
        try FileManager.default.makePrivateFolder(folder)
        // Can be written while the phone is locked, but not read
        try data.write(to: file, options: [.atomic, .completeFileProtectionUnlessOpen])
    }
}

extension FileManager {
    /// A folder that is in no backup.
    func makePrivateFolder(_ folder: URL) throws {
        guard !fileExists(atPath: folder.path) else { return }
        try createDirectory(at: folder, withIntermediateDirectories: true)
        var folder = folder, values = URLResourceValues()
        values.isExcludedFromBackup = true
        try folder.setResourceValues(values)
    }
}
