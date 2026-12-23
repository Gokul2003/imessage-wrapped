import Foundation
import Testing
@testable import Wrapped

@MainActor
struct LibraryTests {
    private let folder = URL.temporaryDirectory.appending(path: UUID().uuidString)
    private var file: URL { folder.appending(path: "Story.json") }

    @Test func keepsTheStoryUntilItIsDeleted() throws {
        let library = Library(folder: folder)
        #expect(library.deck == nil)
        try library.save(Example.data())
        #expect(library.deck != nil)
        #expect(Library(folder: folder).deck?.story == library.deck?.story)
        library.delete()
        #expect(library.deck == nil && Library(folder: folder).deck == nil)
        #expect(!FileManager.default.fileExists(atPath: folder.path))
    }

    @Test func findsAStoryThatCouldNotBeReadAtFirst() throws {
        let early = Library(folder: folder)
        try Library(folder: folder).save(Example.data())
        #expect(early.deck == nil)
        early.reload()
        #expect(early.deck != nil)
    }

    @Test func isInNoBackup() throws {
        let library = Library(folder: folder)
        for _ in 0..<2 {
            try library.save(Example.data())
            #expect(try folder.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup == true)
        }
    }

    @Test func aBadFileLeavesTheOldStoryAlone() throws {
        let library = Library(folder: folder)
        try library.save(Example.data())
        #expect(throws: Library.Problem.unreadable) { try library.save(Data("{}".utf8)) }
        #expect(library.deck != nil && Library(folder: folder).deck != nil)
    }

    @Test func aDamagedFileIsNoStory() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data("half a st".utf8).write(to: file)
        #expect(Library(folder: folder).deck == nil)
    }
}
