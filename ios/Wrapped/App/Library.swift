import SwiftUI

/// The story on this phone. It is one file, which iOS keeps encrypted while the phone is locked, and which is in no backup.
/// Deleting it, or the app, removes everything the app knows.
@MainActor
@Observable
final class Library {
    private(set) var deck: Deck?
    private let folder: URL
    private var file: URL { folder.appending(path: "Story.json") }

    init(folder: URL = .applicationSupportDirectory.appending(path: "Story")) {
        self.folder = folder
        reload()
    }

    /// iOS may start the app while the phone is locked, and then the file cannot be read yet.
    func reload() {
        if deck == nil { deck = (try? Data(contentsOf: file)).flatMap { try? Self.open($0) } }
    }

    enum Problem: Error {
        /// Not a story, or one with nothing to show.
        case unreadable
    }

    /// Keeps `data` when it is a story that can be played, and leaves the old one alone when it is not.
    func save(_ data: Data) throws {
        let deck = try Self.open(data)
        #if os(iOS)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.complete])
        #else
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        #endif
        // On the folder: a file loses this mark every time it is written
        var folder = folder, values = URLResourceValues()
        values.isExcludedFromBackup = true
        try folder.setResourceValues(values)
        try data.write(to: file, options: [.atomic, .completeFileProtection])
        self.deck = deck
    }

    func delete() {
        try? FileManager.default.removeItem(at: folder)
        PhotoCache.clear()
        deck = nil
    }

    static func open(_ data: Data) throws -> Deck {
        guard let story = try? StoryJSON.decode(data) else { throw Problem.unreadable }
        let deck = Deck(story)
        // The title and the last card are always there. A story needs something in between.
        guard deck.cards.count > 2 else { throw Problem.unreadable }
        return deck
    }

    /// Invented people and numbers, to see what the app does before there is a story.
    static let example: Deck? = Bundle.main.url(forResource: "Example", withExtension: "json").flatMap { try? open(Data(contentsOf: $0)) }
}
