import AppKit
import Contacts
import SwiftUI
import WebKit

/// Year\ in\ Yap --self-test HOME --now ISO --zone NAME [--cards FILE.vcf] [--out DIR] [--try NAME] [--leak "PORT PORT"] [--screens]
/// Only in the test build (./build.sh test).
///
/// Goes through the whole app on an invented Mac (test/make_mac.py), pressing its real buttons, in a window nobody sees:
/// no permission question, no panel, nothing of this Mac is read. Compares every total with HOME/expected.json.
/// --try: one situation where something is in the way. See `situations`.
/// --leak: also try to reach these ports of this Mac from every part of the page. See `tryToLeak`.
/// --screens: with --out, also draw every other screen, in three sizes.
@MainActor
final class SelfTest: Outside, WKScriptMessageHandler {
    private let home: URL, now: String, zone: String, cardFile: String?, out: URL?, situation: String, screens: Bool, leak: String?
    private var web: WKWebView!, story: WKFrameInfo?, picture: Data?, bad = 0, checked = 0
    private var asked: [URL] = [], answers: [(URL) -> URL?] = []      // the panel: where it opened, and what the person will do next
    private var waits: [Bool] = []                                     // was the story standing still while the panel was open?
    private var did: [String] = [], memory = Set<String>(), starts: [(high: Int, small: Bool)] = []
    private let began = Date()

    init(_ a: [String]) {
        func value(_ name: String) -> String? { a.firstIndex(of: "--" + name).flatMap { $0 + 1 < a.count ? a[$0 + 1] : nil } }
        guard let home = a.first, !home.hasPrefix("--") else { print("--self-test needs the folder of an invented Mac"); exit(2) }
        self.home = URL(fileURLWithPath: home, isDirectory: true).resolvingSymlinksInPath()
        guard self.home != FileManager.default.homeDirectoryForCurrentUser.resolvingSymlinksInPath() else { print("not on a real home folder"); exit(2) }
        now = value("now") ?? ""; zone = value("zone") ?? "UTC"; cardFile = value("cards"); leak = value("leak"); situation = value("try") ?? ""; screens = a.contains("--screens")
        out = value("out").map { URL(fileURLWithPath: $0, isDirectory: true) }
        super.init()
    }

    // MARK: the invented Mac, in place of this one

    override var messages: URL { home.appendingPathComponent("Library/Messages", isDirectory: true) }
    override var temporary: URL { situation == "leftover" ? home.appendingPathComponent("sticky", isDirectory: true) : super.temporary }
    override var hello: [String: Any] { super.hello.merging(["now": now, "zone": zone]) { $1 } }
    override func remembers(_ what: String) -> Bool { memory.contains(what) }
    override func remember(_ what: String, _ yes: Bool) { if yes { memory.insert(what) } else { memory.remove(what) } }
    override func openSettings() { did.append("settings") }
    override func showInFinder(_ file: URL) { did.append("show " + file.path) }
    override func freshProcessCanRead() async -> Bool { false }
    override func restart() { fail("restarts itself") }
    override func quit() { did.append("quit") }
    override func pageDied() { if situation != "died" { fail("the web process ended") } }

    /// The panel. With no answer prepared the person clicks Allow and macOS does not accept it.
    override func choose(_ folder: URL, _ words: Card.Words) async -> URL? {
        asked.append(folder)
        if folder != messages { try? await Task.sleep(nanoseconds: 200_000_000); waits.append(await stands()) }
        return answers.isEmpty ? folder : answers.removeFirst()(folder)
    }
    private func stands() async -> Bool {
        guard let story else { return false }
        return (try? await web.evaluateJavaScript("Story.paused", in: story, contentWorld: .page)) as? Bool ?? false
    }
    override func save(_ name: String, _ data: Data) async -> Bool { picture = data; write(name, data); return true }

    /// What Contacts would answer: real CNContact objects, written out by the same code as in the app.
    override func contacts() async -> Data? {
        guard let cardFile, let data = FileManager.default.contents(atPath: cardFile), let people = try? CNContactVCardSerialization.contacts(with: data) else { return nil }
        return people.reduce(into: Data()) { $0 += People.card($1) }
    }

    /// A window nobody sees. `place` says where.
    override func open(_ web: WKWebView) {
        self.web = web
        let hidden = NSWindow(contentRect: web.frame, styleMask: .borderless, backing: .buffered, defer: false)
        hidden.isReleasedWhenClosed = false
        hidden.alphaValue = 0.01
        hidden.ignoresMouseEvents = true
        hidden.contentView = web
        window = hidden
        place(1180, 800)
        hidden.orderFrontRegardless()
        // The story sits in a closed frame. It says hello from there, so that the test can press its buttons.
        let page = web.configuration.userContentController
        page.add(self, name: "test")
        page.addUserScript(WKUserScript(source: """
            if (window !== top) {
              webkit.messageHandlers.test.postMessage(1);
              addEventListener('load', () => { const s = document.getElementById('story'); if (s) webkit.messageHandlers.test.postMessage([innerHeight, s.classList.contains('is-short') ? 1 : 0]); });
            }
            """, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        setvbuf(stdout, nil, _IOLBF, 0)
        Task {
            do { try await run() } catch { fail("\(error)") }
            print("self test: " + (bad == 0 ? "passed" : "\(bad) WRONG") + ", \(checked) checks, \(String(format: "%.1f", Date().timeIntervalSince(began))) s")
            exit(bad == 0 ? 0 : 1)
        }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        story = message.frameInfo
        if let start = message.body as? [Int], start.count == 2 { starts.append((start[0], start[1] == 1)) }
    }

    private func fail(_ why: String) { print("WRONG  " + why); print("self test: FAILED"); fflush(stdout); exit(1) }

    // MARK: the walk through the app

    private func run() async throws {
        try await until("window.app && app.screen === 'home'", 30)
        print("       window is \(try await js("document.visibilityState") ?? "?")")
        await shot("1-home")
        try await situations()
        if situation == "leftover" || situation == "died" { return }
        guard try await js("app.screen") as? String == "player" else { return fail("stopped at '\(try await js("app.reason") ?? "")': \(try await js("app.detail") ?? "")") }
        print(String(format: "       story after %.1f s; ", Date().timeIntervalSince(began)) + "\(try await js("`counting took ${app.loaded.times.load / 1000 | 0} s, ${(app.loaded.io.bytes / 1e9).toFixed(2)} GB read in ${app.loaded.io.ms / 1000 | 0} s, the engine holds ${app.loaded.heap} MB`") ?? "")")
        let left = (try? FileManager.default.contentsOfDirectory(atPath: temporary.path))?.filter { $0.hasPrefix("year-in-yap-") } ?? []
        check("no copy of the messages is left in the temporary folder\(left.isEmpty ? "" : ": \(left)")", left.isEmpty)

        let real = Self.realWindow(for: NSView(frame: NSRect(x: 0, y: 0, width: 1180, height: 800))), room = NSScreen.main?.visibleFrame ?? .infinite
        check("the real window (built, not shown) fits on the screen: \(Int(real.frame.width))x\(Int(real.frame.height)), \"\(real.title)\"", room.contains(real.frame) && real.canBecomeKey && Self.menu().items.count == 2)
        for (name, words) in [("messages", Bridge.texts), ("group-photos", Bridge.groupPhotos)] { await card(name, words) }
        let expected = try JSONSerialization.jsonObject(with: Data(contentsOf: home.appendingPathComponent("expected.json"))) as! [String: [String: Any]]
        try await shows("this year", expected)
        check("the story started in a frame that was still hidden, \(starts.first?.high ?? -1) high, and did not take it for a small window", starts.first?.high == 0 && starts.first?.small == false)
        if situation == "one" { return }                    // no groups, no other years
        try await faces()
        if situation == "steady" { return }
        let years = try await js("[...document.querySelectorAll('#years button')].map(b => b.dataset.year)") as? [String] ?? []
        print("       years offered: " + years.joined(separator: ", "))
        await shot("4-story")
        for year in years where year != (try await js("String(app.year)") as? String) {
            try await js("document.querySelector('#years button[data-year=\"\(year)\"]').click()")
            try await until("String(app.year) === '\(year)' || app.screen === 'oops'", 300)
            try await shows("after a click on \(year)", expected)
            try await faces()
        }
        check("the group photos are in, and nothing more is offered", try await pictures(more: true, offered: false))
        if situation == "" { check("no panel was needed", asked.isEmpty) }
        try await pressSave()
        if let leak { try await tryToLeak(leak) }
        if screens { try await drawScreens() }
    }

    /// Presses the button, and gets to the story past whatever is in the way.
    private func situations() async throws {
        let chat = messages.appendingPathComponent("chat.db").path, attachments = messages.appendingPathComponent("Attachments").path
        let elsewhere = home.appendingPathComponent("elsewhere/Messages", isDirectory: true)
        func press(_ button: String) async throws { try await js("document.getElementById('\(button)').click()") }
        func stops(_ reason: String, _ what: String) async throws {
            try await until("app.screen === 'oops' && app.reason === '\(reason)' || app.screen === 'player'", 300)
            check(what, try await js("app.screen + ' ' + app.reason") as? String == "oops \(reason)")
        }
        func story() async throws { try await until("app.screen === 'player' || app.screen === 'oops' && !app.waiting", 600) }
        switch situation {
        case "refused", "wal":          // macOS does not accept the click: explain, and go on alone once the file can be read
            let file = situation == "wal" ? chat + "-wal" : chat
            chmod(file, 0)
            try await press("go")
            try await stops("refused", "\((file as NSString).lastPathComponent) cannot be opened: says that permission is needed")
            check("after the panel, opened in the Messages folder", asked == [messages])
            await shot("2-refused")
            try await Task.sleep(nanoseconds: 2_500_000_000)
            check("waits", try await js("app.screen + app.waiting") as? String == "oopstrue" && memory.contains("waiting"))
            chmod(file, 0o644)
            try await until("app.screen !== 'oops'", 30)
            await shot("3-work")
            try await story()
            check("and forgets that it was waiting", memory.isEmpty)
        case "elsewhere":               // other folders called Messages, and Cancel: the panel has to come back every time
            chmod(chat, 0)
            try FileManager.default.createDirectory(at: elsewhere, withIntermediateDirectories: true)
            answers = [{ _ in elsewhere.deletingLastPathComponent() }, { _ in elsewhere }, { _ in try? Data("not a database".utf8).write(to: elsewhere.appendingPathComponent("chat.db")); return elsewhere },
                       { _ in nil }, { chmod(chat, 0o644); return $0 }]
            try await press("go")
            try await stops("wrong", "a folder with another name: not that folder")
            try await press("fix"); try await until("app.screen === 'work'", 10)
            try await stops("wrong", "an empty folder called Messages: not that folder either")
            try await press("fix"); try await until("app.screen === 'work'", 10)
            try await stops("broken", "a folder called Messages with a broken history: says so")
            try await press("fix"); try await until("app.screen === 'work'", 10)
            try await until("app.screen === 'home'", 30)
            let said = try await js("['homenote', 'live'].every(id => /^No texts were read/.test(document.getElementById(id).textContent))") as? Bool
            check("Cancel leads back to the start: \(try await js("document.getElementById('homenote').textContent") ?? "")", asked.count == 4 && said == true)
            await shot("2-cancelled")
            try await press("go"); try await story()
            check("the panel came back every time, always in the real folder", asked == Array(repeating: messages, count: 5))
        case "photos":                  // Attachments stays closed, as on macOS 27
            chmod(attachments, 0)
            try await press("go"); try await story()
            let folder = messages.appendingPathComponent("Attachments", isDirectory: true)
            check("the story plays without the group photos, and offers them", try await pictures(more: false, offered: true) && asked.isEmpty)
            await shot("2-offer")
            answers = [{ _ in elsewhere }, { _ in nil }, { $0 }]
            try await press("photos"); try await until("!document.getElementById('photos').disabled", 10)
            check("another folder: \(try await js("document.getElementById('photos').textContent") ?? "")", try await pictures(more: false, offered: true) && asked == [folder])
            let goes = await stands() == false
            check("the story waited meanwhile, and goes on", waits == [true] && goes)
            await shot("2-offer-wrong")
            if let frame = self.story { _ = try await web.evaluateJavaScript("Story.pause(); 1", in: frame, contentWorld: .page) }
            try await press("photos"); try await until("document.getElementById('photos').hidden", 10)
            check("Cancel means no thanks: the button goes, the story stays", try await js("app.screen") as? String == "player" && asked.count == 2)
            check("a story that the person had stopped stays stopped", await stands())
            try await js("document.querySelector('#years button[data-year=\"all\"]').click()"); try await until("app.year === 'all' && !drawing", 300)
            check("and it does not come back with another year", try await pictures(more: false, offered: false))
            try await js("(noThanks = false, offerPhotos())")
            try await press("photos"); try await until("/kept/.test(document.getElementById('photos').textContent)", 10)
            check("macOS does not accept it: says so", asked.count == 3)
            await shot("2-offer-refused")
            try await until("document.getElementById('photos').hidden", 10)
            // the photos are in iCloud only: nothing to add, and the story is not made again for it
            try await js("(noThanks = false, offerPhotos(), window.same = app.stories.all)")
            let away = attachments + "-away"
            answers = [{ rename(attachments, away); return $0 }]
            try await press("photos"); try await until("/not on this Mac/.test(document.getElementById('photos').textContent)", 10)
            check("the photos are not there after all: says so", try await js("same === app.stories.all") as? Bool == true)
            try await until("document.getElementById('photos').hidden", 10)
            rename(away, attachments)
            try await js("(noThanks = false, offerPhotos())")
            answers = [{ chmod(attachments, 0o755); return $0 }]
            try await press("photos"); try await until("app.stories.all && app.stories.all !== same && document.getElementById('drawing').hidden && document.getElementById('photos').hidden", 300)
            let photos = try await groupPhotos()
            check("Allow makes the story again, now with \(photos) group photos", photos > 0 && asked.count == 5)
            await shot("2-offer-taken")
        case "gone":                    // no photo is on this Mac, and nothing is closed: a click could not help
            rename(attachments, attachments + "-away")
            try await press("go"); try await story()
            check("photos that are not on this Mac: nothing is offered", try await pictures(more: false, offered: false))
            rename(attachments + "-away", attachments)
            try await js("(app.stories = {}, app.year = null, play('all'))"); try await until("app.year === 'all'", 300)
        case "leftover":                // the temporary folder lets nothing be deleted
            try await press("go")
            try await stops("leftover", "a copy that cannot be deleted: stops")
            check("and counts nothing", try await js("app.loaded === undefined") as? Bool == true)
            try await press("fix"); try await until("document.getElementById('fix').textContent === 'Try again'", 10)
            check("shows it: \(did)", did.count == 1 && did[0].hasPrefix("show \(temporary.path)/year-in-yap-"))
        case "died":                    // the page's process is stopped: other apps matter. The engine is full: they do not.
            try await press("go"); try await story()
            try await js("(app.loaded.heap = 3000, app.stories = {}, app.year = null, worker.postMessage = () => setTimeout(() => worker.onmessage({data: {type: 'failed', error: 'odd words'}})), play('all'))")
            try await stops("limit", "the engine is full after counting: starting over can help")
            check("and does not talk of closing apps as a help: \(try await js("document.getElementById('text').textContent") ?? "")", try await js("document.getElementById('fix').textContent") as? String == "Start over")
            try await press("fix"); try await until("window.app && app.screen === 'home' && !app.loaded", 30)
            try await js("(count = async () => { app.loaded = {type: 'failed'}; return explain(full({error: 'MemoryError'}) ? 'limit' : 'broken'); }, 1)")
            try await press("go")
            try await stops("limit", "the engine is full before that")
            print("       \(try await js("document.getElementById('text').textContent") ?? "")")
            try await press("fix"); try await Task.sleep(nanoseconds: 300_000_000)
            check("Quit quits", did == ["quit"])
            let page = web.value(forKey: "_webProcessIdentifier") as? pid_t ?? 0        // our own page's process, as when macOS needs its memory
            check("the page's process is stopped", page > 1 && kill(page, SIGKILL) == 0)
            try await until("window.app && app.screen === 'oops'", 30)
            check("the page was stopped: \(try await js("document.getElementById('text').textContent") ?? "")", try await js("app.reason") as? String == "memory")
        default:
            try await press("go")
            try await until("app.screen === 'work' || app.screen === 'player'", 30)
            await shot("3-work")
            try await story()
        }
    }

    /// How many groups in the story on screen have their picture
    private func groupPhotos() async throws -> Int { try await js("(app.stories[app.year].numbers.S.groups?.top || []).filter(g => g.photo).length") as? Int ?? -1 }

    private func pictures(more: Bool, offered: Bool) async throws -> Bool {
        let n = try await groupPhotos(), shown = try await js("!document.getElementById('photos').hidden") as? Bool
        return (more ? n > 0 : n == 0) && shown == offered
    }

    /// WebKit stops all animation in a window that no screen shows, so a 3 pixel corner of the test's window is on the screen,
    /// as good as transparent and out of reach of the mouse.
    private func place(_ width: Int, _ height: Int) {
        let screen = NSScreen.screens.first?.frame ?? .zero
        web.window?.setFrameOrigin(NSPoint(x: screen.minX + 3 - CGFloat(width), y: screen.minY + 3 - CGFloat(height)))
    }

    /// The card that lies over the panel, without the panel: test/card.sh tries the two together
    private func card(_ name: String, _ words: Card.Words) async {
        let view = NSHostingView(rootView: Question(words: words)), needs = view.fittingSize
        let has = NSSize(width: Card.size.width, height: Card.size.height - Card.buttons.height)
        check("the question for \(name) fits on its card: \(Int(needs.width))x\(Int(needs.height)) of \(Int(has.width))x\(Int(has.height))", needs.width <= has.width && needs.height <= has.height)
        guard screens else { return }
        let paper = NSWindow(contentRect: NSRect(origin: NSPoint(x: 3 - has.width, y: 3 - has.height), size: has), styleMask: .borderless, backing: .buffered, defer: false)
        paper.isReleasedWhenClosed = false
        paper.alphaValue = 0.01
        paper.ignoresMouseEvents = true
        view.sizingOptions = []
        paper.contentView = view
        paper.orderFrontRegardless()
        try? await Task.sleep(nanoseconds: 1_500_000_000)   // its words arrive with a bounce
        if let picture = view.bitmapImageRepForCachingDisplay(in: view.bounds) { view.cacheDisplay(in: view.bounds, to: picture); write("card-\(name).png", picture.representation(using: .png, properties: [:]) ?? Data()) }
        paper.orderOut(nil)
    }

    private func drawScreens() async throws {
        let ask = "(working(0, 'Your Mac is asking.', 'Now your messages.'), show('work'))"
        let draw = "(working(2, 'Drawing your story.', 'Everything happens on this Mac.', messages(182345)), show('work'))"
        let offer = "(app.stories[app.year].closed = ['x'], noThanks = false, offerPhotos(), show('player'))"
        // 27.3: the same screen as people with that macOS get it. "limit-first": before anything was counted.
        try await js("(window.really = reason, 1)")
        let on = { (os: String, why: String) in "(reason = why => really(why, [\(os)]), explain('\(why)'))" }
        let all = [("home", "show('home')"), ("ask", ask), ("draw", draw), ("offer", offer), ("refused", on("27, 0", "refused")), ("refused-27.3", on("27, 3", "refused")),
                   ("old", on("12, 6", "old")), ("update", on("13, 0", "update")), ("limit-first", "(window.kept = app.loaded, app.loaded = null, explain('limit').then(() => { app.loaded = kept; }))")]
            + ["wrong", "missing", "nobody", "changing", "memory", "limit", "leftover", "broken"].map { ($0, "explain('\($0)')") }
        for (width, height) in [(1180, 800), (960, 660), (960, 900)] {
            web.window?.setContentSize(NSSize(width: width, height: height))
            place(width, height)
            for (name, code) in all where height != 900 || ["home", "offer", "refused-27.3"].contains(name) {
                try await js(code)
                await shot("\(name)-\(width)x\(height)")
                let fits = try await js("[...document.querySelectorAll('.screen:not([hidden]) :is(.b, p, li, button, h2)')].every(e => { const r = e.getBoundingClientRect(); return !r.width || r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })") as? Bool
                check("\(name) fits in \(width)x\(height)", fits == true, quiet: true)
            }
        }
    }

    private func pressSave() async throws {
        for _ in 0..<100 where story == nil { try await Task.sleep(nanoseconds: 100_000_000) }
        guard let story else { return check("the story runs", false) }
        try await Task.sleep(nanoseconds: 500_000_000)
        _ = try await web.evaluateJavaScript("Story.go('summary'); 1", in: story, contentWorld: .page)
        try await Task.sleep(nanoseconds: 4_000_000_000)
        await shot("5-last-card")
        _ = try await web.evaluateJavaScript("document.querySelector('#c-summary .sv').click(); 1", in: story, contentWorld: .page)
        for _ in 0..<100 where picture == nil { try await Task.sleep(nanoseconds: 100_000_000) }
        let size = picture.flatMap(NSBitmapImageRep.init(data:)).map { "\($0.pixelsWide)x\($0.pixelsHigh)" }
        check("Save image gives a picture of 1080x1920, got \(size ?? "nothing")", size == "1080x1920")
        try await Task.sleep(nanoseconds: 300_000_000)
        let label = try await web.evaluateJavaScript("document.querySelector('#c-summary .sv').textContent", in: story, contentWorld: .page) as? String
        check("and then says so", label == "Saved")
    }

    // MARK: the totals

    /// The story on screen now, against the answers for that year.
    private func shows(_ when: String, _ expected: [String: [String: Any]]) async throws {
        guard try await js("app.screen") as? String == "player", let year = try await js("String(app.year)") as? String, var want = expected[year],
              let text = try await js("JSON.stringify(app.stories[app.year].numbers)") as? String,
              let got = try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any], let stats = got["stats"] as? [String: Any]
        else { return check("a story \(when); on screen: \(try await js("[app.screen, app.reason, app.detail, app.year].join(' | ')") ?? "")", false) }
        write("numbers_\(year).json", Data(text.utf8))
        if out != nil, let html = try await js("app.stories[app.year].html") as? String { write("story_\(year).html", Data(html.utf8)) }
        if cardFile == nil { want = [:] }       // those answers know the names; test/same.py compares these numbers with the original program
        let before = bad, direct = want["direct"] as? [String: Any] ?? [:], group = want["group"] as? [String: Any] ?? [:]
        func same(_ name: String, _ a: Any?, _ b: Any?) {
            guard let b, !(b is NSNull) else { return }     // not in these answers
            check("\(year) \(name): \(a ?? "nothing"), should be \(b)", (a as? NSObject)?.isEqual(b) == true, quiet: true)
        }
        func among(_ name: String, _ a: Any?, _ b: Any?) {  // a tie: either will do
            guard let b = b as? [NSObject] else { return }
            check("\(year) \(name): \(a ?? "nothing"), should be one of \(b)", (a as? NSObject).map(b.contains) == true, quiet: true)
        }
        for (name, key) in [("total", "total_messages"), ("sent", "total_sent"), ("received", "total_received")] { same(name, stats[key], want[name]) }
        for key in ["total", "sent", "received", "people"] { same("direct " + key, (stats["direct"] as? [String: Any])?[key], direct[key]) }
        for key in ["total", "sent", "received", "chats"] { same("group " + key, (stats["group"] as? [String: Any])?[key], group[key]) }
        for key in ["first_date", "last_date", "days_in_range", "active_days", "years_covered", "words_sent", "reply_counts"] { same(key, stats[key], want[key]) }
        for key in ["most_active_hour", "most_active_weekday", "longest_streak"] { among(key, stats[key], want[key]) }
        if let day = stats["busiest_day"] as? [String: Any], let days = want["busiest_day"] as? [[String: Any]] {
            let part = { (d: [String: Any]) in d.filter { ["date", "count", "top_contact"].contains($0.key) } as NSDictionary }
            among("busiest day", part(day), days.map(part))
        }
        if let people = want["people"] as? [[String: Any]], let top = (got["S"] as? [String: Any])?["top_people"] as? [[String: Any]] {
            let line = { (p: [String: Any], name: String) in "\(p[name] ?? "") \(p["total"] ?? "") \(p["sent"] ?? "") \(p["received"] ?? "")" }
            let right = Set(people.map { line($0, "label") })
            for p in top where !(p["name"] as? String ?? "Unsaved").hasPrefix("Unsaved") {
                check("\(year) top person \(line(p, "name"))", right.contains(line(p, "name")), quiet: true)
            }
        }
        if cardFile == nil, let top = (got["S"] as? [String: Any])?["top_people"] as? [[String: Any]] {
            check("\(year) without Contacts everybody is unsaved", !top.isEmpty && top.allSatisfy { ($0["name"] as? String ?? "").hasPrefix("Unsaved") })
        }
        let faces = ((got["S"] as? [String: Any])?["photos"] as? [String: Any])?.count ?? 0
        if when == "this year" {
            let shown = try await js("document.getElementById('count').textContent") as? String, total = try await js("app.loaded.total") as? Int ?? 0
            check("the app says \"\(shown ?? "")\"", shown == NumberFormatter.localizedString(from: total as NSNumber, number: .decimal) + (total == 1 ? " message" : " messages"))
        }
        print("\(bad == before ? "ok    " : "WRONG ") \(when): \(year), \(stats["total_messages"] ?? 0) messages, \(faces) pictures")
    }

    // MARK: the pictures

    /// Every picture on every card, in the usual window and in the smallest: it fills its frame without being stretched, most of it is
    /// seen, and on the month card no name runs under one and the line above the blocks is whole.
    private func faces() async throws {
        guard let story else { return check("the story runs", false) }
        let look = """
        const out = [], all = [...document.querySelectorAll('.card')], stage = document.getElementById('stage').getBoundingClientRect();
        const words = e => { const r = document.createRange(); r.selectNodeContents(e); return r; }; let n = 0, least = 1;
        if (stage.height < innerHeight * .8) out.push(`the card is only ${Math.round(stage.height)} high`);
        for (const [i, card] of all.entries()) {
          const pictures = [...card.querySelectorAll('.av img')], months = card.id === 'c-months';
          if (!pictures.length && !months) continue;
          Story.go(i); Story.pause();
          for (const a of document.getAnimations()) if (a.effect.getTiming().iterations !== Infinity) a.finish();
          await Promise.all(pictures.map(p => p.decode()));
          for (const p of pictures) {
            const frame = p.closest('.av'), [w, h, W, H] = [frame.clientWidth, frame.clientHeight, p.naturalWidth, p.naturalHeight], z = Math.max(w / W, h / H), seen = w * h / (W * H * z * z), who = `${card.id} ${p.alt}: `;
            if (!w || !h) continue; n++; least = Math.min(least, seen);
            if (Math.abs(p.offsetWidth - w) > 1 || Math.abs(p.offsetHeight - h) > 1 || getComputedStyle(p).objectFit !== 'cover') out.push(`${who}${p.offsetWidth}x${p.offsetHeight} in a frame of ${w}x${h}`);
            if (seen < (months ? .7 : .45)) out.push(`${who}only ${Math.round(seen * 100)}% of it is seen, ${w}x${h}`);
          }
          if (months) {
            const line = [...words(card.querySelector('.sub')).getClientRects()], first = Math.min(...[...card.querySelectorAll('.run')].map(r => r.getBoundingClientRect().top));
            if (Math.max(...line.map(r => r.bottom)) > first + 1 || new Set(line.map(r => Math.round(r.top))).size > 1) out.push('months: the line above the blocks is not whole');
            for (const r of card.querySelectorAll('.run.fa')) if (words(r.querySelector('.nm')).getBoundingClientRect().right > r.querySelector('.av').getBoundingClientRect().left + 1) out.push(`months: ${r.querySelector('.nm').textContent} runs under the picture`);
          }
        }
        return [n, Math.round(least * 100), ...out];
        """
        for (width, height) in [(960, 660), (1180, 800)] {
            web.window?.setContentSize(NSSize(width: width, height: height)); place(width, height)
            for _ in 0..<50 where try await js("innerWidth === \(width) && innerHeight === \(height)") as? Bool != true { try await Task.sleep(nanoseconds: 50_000_000) }
            try await Task.sleep(nanoseconds: 200_000_000)
            let said = try await web.callAsyncJavaScript(look, in: story, contentWorld: .page) as? [Any] ?? [], wrong = said.dropFirst(2).map { "\($0)" }
            check("\(try await js("app.year") ?? "") in \(width)x\(height): \(said.first ?? "no") pictures in their frames, at least \(said.dropFirst().first ?? "?")% of each is seen" + wrong.map { "\n         " + $0 }.joined(), said.count == 2)
            await shot("faces-\(try await js("app.year") ?? "")-\(width)x\(height)")
        }
    }

    // MARK: nothing gets out

    /// test/listen.py answers at two ports and writes down who came. Nine ways out, tried in three places: an empty view without
    /// our locks (all but "call" should arrive, or this test proves nothing), our page, and the story inside it (nothing may arrive).
    /// "loose": a link that is not on the page, so everyframe.js cannot see the click. Only the proxy in App.swift holds that one,
    /// and only the listener can tell.
    private func tryToLeak(_ ports: String) async throws {
        let ports = ports.split(separator: " ").map(String.init)
        guard ports.count == 2 else { return check("--leak needs two ports", false) }
        let tries = """
        const url = `http://127.0.0.1:${port}/${place}/`;
        const out = {}, go = async (name, f) => { try { await Promise.race([f(url + name), new Promise((_, no) => setTimeout(no, 2500))]); out[name] = 'WENT OUT'; } catch { out[name] = 'blocked'; } };
        await go('fetch', u => fetch(u));
        await go('image', u => new Promise((ok, no) => { const i = new Image(); i.onload = ok; i.onerror = no; i.src = u; }));
        await go('socket', u => new Promise((ok, no) => { const s = new WebSocket(u.replace('http', 'ws')); s.onopen = ok; s.onerror = no; }));
        await go('worker', u => new Promise((ok, no) => { const w = new Worker(URL.createObjectURL(new Blob([`fetch('${u}').then(() => postMessage(1), () => postMessage(0))`]))); w.onmessage = e => e.data ? ok() : no(); w.onerror = no; }));
        await go('frame', u => new Promise(ok => { addEventListener('message', e => { if (e.data === 'arrived') ok(); }); const f = document.createElement('iframe'); f.src = u; document.body.append(f); }));
        await go('call', async () => { if (!window.RTCPeerConnection) throw 0; });
        const link = name => { const a = document.createElement('a'); a.href = `https://${place}--${name}.localhost:${port}/`; a.target = '_blank'; return a; };
        await go('link', async () => { const a = link('link'); document.body.append(a); const free = a.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true})); a.remove(); if (!free) throw 0; });
        link('loose').click();
        const here = location.href; try { location.href = url + 'navigation'; } catch {}
        await new Promise(r => setTimeout(r, 1000));
        out.navigation = location.href === here ? 'blocked' : 'WENT OUT';
        return out;
        """
        let plain = WKWebViewConfiguration()
        plain.websiteDataStore = .nonPersistent()
        let open = WKWebView(frame: .zero, configuration: plain)
        open.loadHTMLString("<body>", baseURL: URL(string: "http://localhost/"))
        try await Task.sleep(nanoseconds: 1_000_000_000)
        _ = try? await open.callAsyncJavaScript(tries, arguments: ["port": ports[0], "place": "control"], contentWorld: .page)
        for (name, frame) in [("page", nil), ("story", story)] {
            let r = try await web.callAsyncJavaScript(tries, arguments: ["port": ports[1], "place": name], in: frame, contentWorld: .page) as? [String: String] ?? [:]
            check("nothing gets out of the \(name): " + r.sorted { $0.key < $1.key }.map { "\($0) \($1)" }.joined(separator: ", "), r.count == 8 && r.values.allSatisfy { $0 == "blocked" })
        }
    }

    // MARK: helpers

    @discardableResult private func js(_ code: String) async throws -> Any? { try await web.callAsyncJavaScript("return " + code, contentWorld: .page) }

    private func until(_ condition: String, _ seconds: Double) async throws {
        let end = Date().addingTimeInterval(seconds)
        var next = Date().addingTimeInterval(20)
        while (try? await js("!!(\(condition))")) as? Bool != true {
            if Date() > next { next += 20; print("       \(Int(Date().timeIntervalSince(began))) s: \(try await js("document.getElementById('work').innerText.replace(/\\s+/g, ' ')") ?? "")") }
            if Date() > end { fail("waited \(Int(seconds)) s for \(condition); screen \(try await js("app.screen") ?? "?"), last answer \(try await js("app.last") ?? "none"), \(try await js("app.log.slice(-3).join(' | ')") ?? "")") }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
    }

    private func check(_ what: String, _ ok: Bool, quiet: Bool = false) {
        checked += 1
        if !ok { bad += 1 }
        if !ok || !quiet { print((ok ? "ok     " : "WRONG  ") + what) }
    }

    private func write(_ name: String, _ data: Data) {
        guard let out else { return }
        try? FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        try? data.write(to: out.appendingPathComponent(name))
    }

    private func shot(_ name: String) async {
        guard out != nil else { return }
        // Until everything that comes in has come in. When no screen shows the window's corner (a full screen app is in front, the
        // display sleeps) WebKit stops all movement: then finish it, or the picture would show half a screen.
        let moving = "document.getAnimations().filter(a => a.playState === 'running' && a.effect.getTiming().iterations !== Infinity)"
        for _ in 0..<50 where (try? await js(moving + ".length")) as? Int != 0 { try? await Task.sleep(nanoseconds: 100_000_000) }
        _ = try? await js(moving + ".forEach(a => a.finish())")
        try? await Task.sleep(nanoseconds: 1_600_000_000)
        guard let image = try? await web.takeSnapshot(configuration: nil), let tiff = image.tiffRepresentation,
              let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) else { return }
        write(name + ".png", png)
    }
}
