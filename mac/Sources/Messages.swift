import Darwin
import Foundation

/// Bytes the page may ask for, a range at a time.
protocol Source: AnyObject, Sendable {
    var size: Int64 { get }
    var modified: Double { get }                            // milliseconds, as File.lastModified
    func read(_ range: Range<Int64>) throws -> Data
}

struct Changed: Error {}                                    // the file was written to while we were reading it
struct Failed: Error { let code: Int32 }                    // errno

final class MemorySource: Source {
    let data: Data, modified: Double
    init(_ data: Data, modified: Double = Date().timeIntervalSince1970 * 1000) { self.data = data; self.modified = modified }
    var size: Int64 { Int64(data.count) }
    func read(_ range: Range<Int64>) throws -> Data { data.subdata(in: Int(range.lowerBound)..<Int(range.upperBound)) }
}

/// An open file. Only the asked range is ever in memory.
final class FileSource: Source {
    private let fd: Int32, start: stat, mayChange: Bool
    /// mayChange: this is the live file, not our own frozen copy, so every read checks that it is still the same.
    init(_ path: String, mayChange: Bool = false) throws {
        fd = open(path, O_RDONLY | O_CLOEXEC)
        guard fd >= 0 else { throw Failed(code: errno) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFREG else { close(fd); throw Failed(code: EFTYPE) }
        start = info
        self.mayChange = mayChange
    }
    deinit { close(fd) }
    var size: Int64 { start.st_size }
    var modified: Double { Double(start.st_mtimespec.tv_sec) * 1000 }
    /// Where the open file really is, whatever links led to it
    var place: String { var name = [CChar](repeating: 0, count: Int(MAXPATHLEN)); return fcntl(fd, F_GETPATH, &name) == 0 ? String(cString: name) : "" }
    func read(_ range: Range<Int64>) throws -> Data {
        var data = Data(count: range.count), got = 0
        while got < range.count {
            let n = data.withUnsafeMutableBytes { pread(fd, $0.baseAddress! + got, range.count - got, range.lowerBound + Int64(got)) }
            if n < 0 && errno == EINTR { continue }
            guard n > 0 else { throw Failed(code: n < 0 ? errno : EIO) }
            got += n
        }
        if mayChange { var now = stat(); if fstat(fd, &now) != 0 || !same(now, start) { throw Changed() } }
        return data
    }
}

private func same(_ a: stat, _ b: stat) -> Bool {
    a.st_ino == b.st_ino && a.st_size == b.st_size && a.st_mtimespec.tv_sec == b.st_mtimespec.tv_sec && a.st_mtimespec.tv_nsec == b.st_mtimespec.tv_nsec
}

/// The Messages folder. Everything here only reads.
enum Messages {
    static let home = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Messages", isDirectory: true)

    enum Answer { case ok([String: Source]), refused, missing, changing, failed(Int32), leftBehind(URL) }

    private static let names = ["chat.db", "chat.db-wal"]

    /// Why the history cannot be opened, as an errno, or 0 when it can. The newest messages are in chat.db-wal, so that one has
    /// to open as well if it is there. This can wait for the person: macOS 27.3 and later may ask them. Never call it on the
    /// main thread.
    private static func obstacle(_ folder: URL) -> Int32 {
        for name in names {
            do { _ = try FileSource(folder.appendingPathComponent(name).path) } catch {
                let code = (error as! Failed).code
                if name == names[0] || code != ENOENT { return code }
            }
        }
        return 0
    }

    static func readable(_ folder: URL) -> Bool { obstacle(folder) == 0 }

    /// Refused is what a person can change with a click. Everything else is not about permission.
    static func refused(_ code: Int32) -> Bool { code == EPERM || code == EACCES }

    /// chat.db and its -wal file as they were at one moment.
    ///
    /// Messages keeps writing while we count. APFS can freeze a file: a clone takes no space and no time, and later
    /// writes do not reach it. The clones are deleted at once and stay readable only through our open handles, so
    /// nothing is left behind. Where cloning is not possible we read the files themselves and stop if they change.
    static func snapshot(_ folder: URL, _ temporary: URL) -> Answer {
        let paths = names.map { folder.appendingPathComponent($0).path }
        for attempt in 0..<8 {
            if attempt > 0 { usleep(150_000) }
            switch obstacle(folder) {
            case 0: break
            case ENOENT, ENOTDIR: return .missing
            case let code: return refused(code) ? .refused : .failed(code)
            }
            let before = paths.map(look)
            do {
                guard let taken = try clones(paths, temporary) ?? originals(paths) else { continue }
                let after = paths.map(look)
                if zip(before, after).allSatisfy({ a, b in a == nil && b == nil || a != nil && b != nil && same(a!, b!) }) { return .ok(taken) }
            } catch { return .leftBehind((error as! LeftBehind).folder) }
        }
        return .changing
    }

    private static func look(_ path: String) -> stat? { var info = stat(); return stat(path, &info) == 0 ? info : nil }

    // MARK: clones, and getting rid of them

    private struct LeftBehind: Error { let folder: URL }
    private static let prefix = "year-in-yap-"

    /// nil when this disk cannot clone. Throws when a clone is still there afterwards: a full copy of somebody's messages.
    private static func clones(_ paths: [String], _ temporary: URL) throws -> [String: Source]? {
        let folder = temporary.appendingPathComponent(prefix + UUID().uuidString, isDirectory: true)
        guard mkdir(folder.path, 0o700) == 0 else { return nil }
        var out: [String: Source]? = [:]
        for (path, name) in zip(paths, names) {
            let copy = folder.appendingPathComponent(name).path
            guard clonefile(path, copy, 0) == 0 else {
                if errno == ENOENT && name != names[0] { continue }
                out = nil; break
            }
            unlock(copy)
            chmod(copy, 0o600)
            guard let source = try? FileSource(copy) else { out = nil; break }
            out![name] = source
            unlink(copy)                                    // its name is gone; what is left is our open handle
        }
        guard delete(folder) else { throw LeftBehind(folder: folder) }
        return out
    }

    /// A file that is locked in Finder gives a locked clone, and a locked file cannot be deleted
    private static func unlock(_ path: String) {
        if let flags = look(path)?.st_flags, flags & UInt32(UF_IMMUTABLE | UF_APPEND) != 0 { chflags(path, flags & ~UInt32(UF_IMMUTABLE | UF_APPEND)) }
    }

    /// Only an empty folder can be removed this way, so yes means that the clones are really gone
    private static func delete(_ folder: URL) -> Bool {
        for name in names { let copy = folder.appendingPathComponent(name).path; unlock(copy); unlink(copy) }
        return rmdir(folder.path) == 0
    }

    /// Clones have a name for less than a millisecond. If the app was stopped in just that moment, this removes them at the next start.
    static func sweep(_ temporary: URL) {
        for name in (try? FileManager.default.contentsOfDirectory(atPath: temporary.path)) ?? [] where name.hasPrefix(prefix) { _ = delete(temporary.appendingPathComponent(name)) }
    }

    private static func originals(_ paths: [String]) -> [String: Source]? {
        guard let db = try? FileSource(paths[0], mayChange: true) else { return nil }
        // The -wal file changes with every message, so it is taken whole. It is small.
        guard look(paths[1]) != nil else { return [names[0]: db] }
        guard let wal = try? FileSource(paths[1]), let data = try? wal.read(0..<wal.size) else { return nil }
        return [names[0]: db, names[1]: MemorySource(data, modified: wal.modified)]
    }

    // MARK: group photos

    /// The pictures of group chats, by their paths in the Messages folder. Nothing else under Attachments is ever asked for, and
    /// nothing outside it is given. closed: macOS did not let us open these, although chat.db is open. A picture that is not on
    /// this Mac at all (it can be in iCloud only) is in neither list. This too can wait for the person.
    static func pictures(_ paths: [String], in folder: URL) -> (open: [(path: String, source: Source)], closed: [String]) {
        var open: [(path: String, source: Source)] = [], closed: [String] = []
        let root = realpath(folder.appendingPathComponent("Attachments").path, nil).map { name in defer { free(name) }; return String(cString: name) + "/" }
        for path in paths where path.hasPrefix("Attachments/") && !path.split(separator: "/").contains("..") {
            do {
                let source = try FileSource(folder.appendingPathComponent(path).path)
                if let root, source.place.hasPrefix(root), source.size < 40_000_000 { open.append((path, source)) }
            } catch { if refused((error as! Failed).code) { closed.append(path) } }
        }
        return (open, closed)
    }
}
