import Foundation
import WebKit

/// Everything the page can do on this Mac: ask for the permissions, read its files in ranges, save the picture.
/// The page is served from wrapped://app/, which never leaves this process.
@MainActor
final class Bridge: NSObject, WKURLSchemeHandler, WKScriptMessageHandlerWithReply {
    static let scheme = "wrapped", origin = "\(scheme)://app/"
    private let outside: Outside
    private let pages = Bundle.main.resourceURL!.appendingPathComponent("web", isDirectory: true)
    private let disk = DispatchQueue(label: "files", qos: .userInitiated)
    private var folder: URL                                 // where the history is read from
    private var sources: [String: Source] = [:]
    private var live = Set<ObjectIdentifier>()              // requests that WebKit has not given up on
    private var waiting: Task<Void, Never>?
    private var leftBehind: URL?

    init(_ outside: Outside) {
        self.outside = outside
        folder = outside.messages
        super.init()
    }

    // MARK: files for the page

    private static let types = ["html": "text/html", "js": "text/javascript", "mjs": "text/javascript", "css": "text/css",
                                "json": "application/json", "wasm": "application/wasm"]

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        let url = task.request.url!, path = String(url.path.dropFirst()), id = ObjectIdentifier(task)
        live.insert(id)
        func answer(_ status: Int, _ type: String, _ data: Data, _ more: [String: String] = [:]) {
            guard live.remove(id) != nil else { return }
            let head = ["Content-Type": type, "Content-Length": String(data.count), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"]
            task.didReceive(HTTPURLResponse(url: url, statusCode: status, httpVersion: "HTTP/1.1", headerFields: head.merging(more) { $1 })!)
            task.didReceive(data)
            task.didFinish()
        }
        if path.hasPrefix("data/") {
            guard let source = sources[String(path.dropFirst(5))], let range = Self.range(task.request.value(forHTTPHeaderField: "Range"), source.size)
            else { return answer(404, "text/plain", Data()) }
            disk.async {
                let result = Result { try source.read(range) }
                DispatchQueue.main.async {
                    switch result {
                    case .success(let data): answer(206, "application/octet-stream", data, ["Content-Range": "bytes \(range.lowerBound)-\(range.upperBound - 1)/\(source.size)"])
                    case .failure(let error): answer(error is Changed ? 409 : 500, "text/plain", Data())
                    }
                }
            }
            return
        }
        let file = pages.appendingPathComponent(path.isEmpty ? "index.html" : path).standardizedFileURL
        guard file.path.hasPrefix(pages.standardizedFileURL.path + "/"), let data = try? Data(contentsOf: file, options: .mappedIfSafe)
        else { return answer(404, "text/plain", Data()) }
        answer(200, Self.types[file.pathExtension] ?? "application/octet-stream", data)
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) { live.remove(ObjectIdentifier(task)) }

    /// "bytes=0-99". The page always asks for a range, and never for more than a few megabytes.
    private static func range(_ header: String?, _ size: Int64) -> Range<Int64>? {
        guard let header, header.hasPrefix("bytes=") else { return nil }
        let ends = header.dropFirst(6).split(separator: "-").compactMap { Int64($0) }
        guard ends.count == 2, ends[0] >= 0, ends[0] <= ends[1], ends[1] < size, ends[1] - ends[0] < 16 << 20 else { return nil }
        return ends[0]..<ends[1] + 1
    }

    private func offer(_ list: [(path: String, source: Source)]) -> [[String: Any]] {
        list.map { path, source in
            let id = UUID().uuidString
            sources[id] = source
            return ["path": path, "file": ["url": Self.origin + "data/" + id, "size": source.size, "lastModified": source.modified] as [String: Any]]
        }
    }

    // MARK: questions from the page

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard let body = message.body as? [String: Any], let ask = body["ask"] as? String else { return replyHandler(nil, "?") }
        // The story runs in a frame of its own and may only save its picture
        let ours = message.frameInfo.isMainFrame && message.frameInfo.securityOrigin.protocol == Self.scheme
        guard ours || ask == "save" else { return replyHandler(nil, "no") }
        let paths = Array((body["paths"] as? [String] ?? []).prefix(500))
        Task {
            switch ask {
            case "hello": replyHandler(outside.hello, nil)
            case "resume": replyHandler(await resume(), nil)
            case "contacts": replyHandler(await outside.contacts().map { offer([("contacts.vcf", MemorySource($0))]) } ?? [], nil)
            case "messages": replyHandler(await messages(anew: body["anew"] as? Bool == true), nil)
            case "wait": replyHandler(await untilReadable(), nil)
            case "settings": outside.openSettings(); replyHandler(true, nil)
            case "attachments":
                let found = await pictures(paths)
                replyHandler(["files": offer(found.open), "closed": found.closed] as [String: Any], nil)
            case "photos": replyHandler(await photos(paths), nil)
            case "save": replyHandler(await save(body["name"] as? String ?? "", body["data"] as? String ?? ""), nil)
            case "show": leftBehind.map(outside.showInFinder); replyHandler(true, nil)
            case "quit": replyHandler(true, nil); outside.quit()
            default: replyHandler(nil, "?")
            }
        }
    }

    static let texts = Card.Words(title: ["Can we count", "your texts?"], text: "This opens one folder: Messages.\nIt is only read, and nothing leaves this Mac.", click: "Just click Allow",
                                  panel: "Your Messages folder is already chosen. Just click Allow.\nIt is only read, and nothing leaves this Mac.",
                                  other: "Your Messages folder is not chosen any more. Click Cancel and start again.")
    static let groupPhotos = Card.Words(title: ["Group photos", "as well?"], text: "They are in one more folder: Attachments.\nOnly the pictures of your group chats are read.", click: "Just click Allow",
                                        panel: "The group photos are in this folder. It is already chosen, so just click Allow.\nOnly the pictures of your group chats are read, and nothing leaves this Mac.",
                                        other: "The folder with the group photos is not chosen any more. Click Cancel to go on without them.")

    private func same(_ a: URL, _ b: URL) -> Bool { a.resolvingSymlinksInPath().standardizedFileURL.path == b.resolvingSymlinksInPath().standardizedFileURL.path }

    /// First simply try: an earlier Allow may still hold, or the app has Full Disk Access. Then the panel. How long macOS took to
    /// refuse says nothing about what the person wants, so a refusal always leads to the panel.
    /// anew: the person clicked the button. What they chose before is forgotten, or a wrong folder would come back for ever.
    private func messages(anew: Bool) async -> [String: Any] {
        let own = outside.messages
        if anew { folder = own }
        var answer = await snapshot(folder)
        if case .refused = answer {
            guard let chosen = await outside.choose(own, Self.texts) else { return ["state": "cancelled"] }
            guard same(chosen, own) || chosen.lastPathComponent == "Messages" else { return ["state": "wrong"] }
            answer = await snapshot(chosen)
            // Another folder of that name is fine if a history is in it, a copy on another disk for example
            switch answer {
            case .refused, .missing, .failed: if !same(chosen, own) { return ["state": "wrong"] }
            default: folder = chosen
            }
        }
        switch answer {
        case .ok(let files):
            outside.remember("waiting", false); outside.remember("restarted", false)
            sources = sources.filter { $0.value is MemorySource }                           // an earlier snapshot is no longer needed
            return ["state": "ok", "files": offer(files.sorted { $0.key < $1.key }.map { ($0.key, $0.value) })]
        case .refused: return ["state": "refused"]
        case .missing: return ["state": "missing"]
        case .changing: return ["state": "changing"]
        case .failed(let code): return ["state": "broken", "detail": String(cString: strerror(code))]
        case .leftBehind(let folder): leftBehind = folder; return ["state": "leftover", "detail": folder.path]
        }
    }

    private func snapshot(_ folder: URL) async -> Messages.Answer {
        let temporary = outside.temporary
        return await Task.detached { Messages.snapshot(folder, temporary) }.value
    }

    // MARK: group photos

    private func pictures(_ paths: [String]) async -> (open: [(path: String, source: Source)], closed: [String]) {
        let folder = folder
        return await Task.detached { Messages.pictures(paths, in: folder) }.value
    }

    /// macOS 27 can keep Attachments closed after the click on Messages. This is the same click once more, one folder further in.
    /// Only when the person asks for it: the story is already there without these pictures.
    private func photos(_ paths: [String]) async -> String {
        let attachments = folder.appendingPathComponent("Attachments", isDirectory: true)
        guard let chosen = await outside.choose(attachments, Self.groupPhotos) else { return "cancelled" }
        let now = await pictures(paths)
        if !now.open.isEmpty { return "ok" }
        return now.closed.isEmpty ? "missing" : same(chosen, attachments) ? "refused" : "wrong"
    }

    // MARK: Full Disk Access, only when macOS does not accept the panel

    /// Was the app waiting for this when it was last quit, and has it come? Then it goes on without another click.
    private func resume() async -> Bool {
        let folder = outside.messages
        guard outside.remembers("waiting") else { return false }
        return await Task.detached { Messages.readable(folder) }.value
    }

    /// Answers once the history can be read. If only a fresh process is let in, the app starts itself again and goes on from there.
    private func untilReadable() async -> Bool {
        waiting?.cancel()
        outside.remember("waiting", true)
        let folder = outside.messages
        let task = Task { [outside] in
            for round in 1... {
                if await Task.detached(operation: { Messages.readable(folder) }).value { return }
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                if Task.isCancelled { return }
                if round % 3 == 0, !outside.remembers("restarted"), await outside.freshProcessCanRead() {
                    outside.remember("restarted", true)     // once only, so this can never go round in circles
                    outside.restart()
                }
            }
        }
        waiting = task
        await task.value
        return !task.isCancelled
    }

    // MARK: the picture

    private func save(_ name: String, _ base64: String) async -> Bool {
        guard let data = Data(base64Encoded: base64), data.starts(with: [0x89, 0x50, 0x4E, 0x47]) else { return false }
        return await outside.save(name.hasSuffix(".png") && !name.contains("/") ? name : "year-in-yap.png", data)
    }
}
