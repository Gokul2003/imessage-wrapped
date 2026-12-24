import AppKit
import ScreenCaptureKit

/// See card.sh. The app's own Outside.choose, with a real open panel, on an invented folder.
@main @MainActor
final class CardTest: NSObject, NSApplicationDelegate {
    private let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true), live = CommandLine.arguments.contains("live")
    private let shots = ProcessInfo.processInfo.environment["SHOTS"].flatMap { $0.isEmpty ? nil : URL(fileURLWithPath: $0, isDirectory: true) }
    private let outside = Outside(), page = NSTextField(labelWithString: "This is only a test.")
    private var bad = 0, answer: String?

    static func main() {
        let app = NSApplication.shared, test = CardTest()
        app.delegate = test
        app.setActivationPolicy(.accessory)
        withExtendedLifetime(test) { app.run() }
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        setvbuf(stdout, nil, _IOLBF, 0)
        page.font = .systemFont(ofSize: 80, weight: .black)
        outside.window = Outside.realWindow(for: page)
        outside.window!.collectionBehavior = .fullScreenPrimary
        outside.window!.orderBack(nil)
        Task {
            await live ? withThePointer() : inTheBackground()
            print(bad == 0 ? "the card: passed" : "the card: \(bad) WRONG")
            exit(bad == 0 ? 0 : 1)
        }
    }

    // MARK: looking

    private var window: NSWindow { outside.window! }
    private var panel: NSOpenPanel? { NSApp.windows.lazy.compactMap { $0 as? NSOpenPanel }.first { $0.isVisible } }
    private var pieces: Int { panel?.childWindows?.filter { type(of: $0) == NSWindow.self }.count ?? 0 }      // ours: during a search macOS puts one of its own there
    private func check(_ what: String, _ ok: Bool) { print(ok ? "ok     " + what : "WRONG  " + what); if !ok { bad += 1 } }
    private func nap(_ seconds: Double) async { try? await Task.sleep(nanoseconds: UInt64(seconds * 1e9)) }
    private func until(_ done: () -> Bool) async { for _ in 0..<500 { if done() { return }; await nap(0.01) } }     // at most about 5 seconds

    private func ask() async {
        answer = nil
        Task { answer = await outside.choose(folder, Bridge.texts)?.lastPathComponent ?? "cancelled" }
        await up()
    }
    private func up() async { await until { under(allow) == "panel" }; await nap(0.5) }     // the first one in a program takes macOS about a second

    /// The question that comes some time after the last click
    private func askLater() { answer = nil; Task { answer = await outside.choose(folder, Bridge.groupPhotos, later: true)?.lastPathComponent ?? "cancelled" } }
    private var inSight: Bool { window.occlusionState.contains(.visible) }
    private var noPanel: Bool { !NSApp.windows.contains { $0 is NSOpenPanel && $0.isVisible } }

    /// Another app is in front, and our window can be seen all the same. Finder, because it is always there and never fills the screen
    private func stepBack() async {
        NSApp.activate(ignoringOtherApps: true); window.makeKeyAndOrderFront(nil)
        await until { NSApp.isActive && inSight }
        NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.finder").first?.activate(options: [])
        await until { !NSApp.isActive }
        window.orderFrontRegardless()
        await until { inSight }
    }
    /// From the bottom right of the panel, or from its top left when negative
    private func point(_ x: CGFloat, _ y: CGFloat) -> NSPoint { let f = panel?.frame ?? .zero; return NSPoint(x: x < 0 ? f.minX - x : f.maxX - x, y: y < 0 ? f.maxY + y : f.minY + y) }
    private var allow: NSPoint { point(60, 32) }
    private var cancel: NSPoint { point(147, 32) }

    /// The window that gets a click here. In the background other apps are in front, and are skipped.
    private func under(_ p: NSPoint) -> String {
        var below = 0
        repeat {
            below = NSWindow.windowNumber(at: p, belowWindowWithWindowNumber: below)
            if let ours = NSApp.window(withWindowNumber: below) { return ours === panel ? "panel" : ours === window ? "page" : "card" }
        } while below != 0 && !live
        return "nothing of ours"
    }

    /// Only windows of this test are in it
    private func picture(_ f: NSRect, _ scale: Double) async -> NSBitmapImageRep? {
        guard let all = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false), let app = all.applications.first(where: { $0.processID == getpid() }) else { return nil }
        let how = SCStreamConfiguration()
        how.sourceRect = CGRect(x: f.minX, y: NSScreen.screens[0].frame.height - f.maxY, width: f.width, height: f.height)
        how.width = Int(f.width * scale); how.height = Int(f.height * scale); how.showsCursor = false
        return (try? await SCScreenshotManager.captureImage(contentFilter: SCContentFilter(display: all.displays[0], including: [app], exceptingWindows: []), configuration: how)).map(NSBitmapImageRep.init(cgImage:))
    }
    private func shot(_ name: String) async {
        guard let shots else { return }
        try? await picture(window.frame, 1.5)?.representation(using: .png, properties: [:])?.write(to: shots.appendingPathComponent(name + ".png"))
    }

    /// Are Cancel and Allow drawn in full? The windows say nothing about that, because another process draws these two. So this
    /// looks along a line through both, below their words: two coloured stretches, and paper on either side
    private func bothButtons(_ when: String) async {
        let free = Card.buttons, f = panel?.frame ?? .zero
        guard let line = await picture(NSRect(x: f.maxX - free.width, y: f.minY, width: free.width, height: free.height), 1) else { return print("       no picture of the buttons \(when): this terminal may not record the screen") }
        let coloured = (0..<line.pixelsWide).map { x in line.colorAt(x: x, y: line.pixelsHigh - 24)?.usingColorSpace(.sRGB).map { min($0.redComponent, $0.greenComponent, $0.blueComponent) < 0.965 } ?? false }
        let starts = (1..<coloured.count).filter { coloured[$0] && !coloured[$0 - 1] }, ends = (1..<coloured.count).filter { !coloured[$0] && coloured[$0 - 1] }
        check("Cancel and Allow are drawn in full \(when): \(zip(starts, ends).map { "\($0) to \($1)" }.joined(separator: ", ")) of \(coloured.count)", starts.count == 2 && ends.count == 2 && zip(starts, ends).allSatisfy { $1 - $0 > 40 })
    }

    /// Is the card in its place, with only the two buttons free?
    private var covered: Bool { [point(-400, -190), point(-60, -190), point(-60, 20), point(90, -60), point(60, 66), point(220, 32), point(4, -30)].allSatisfy { under($0) == "card" } && under(allow) == "panel" && under(cancel) == "panel" }

    // MARK: the two tests

    private func inTheBackground() async {
        let before = page.subviews.count, person = NSWorkspace.shared.frontmostApplication
        await stepBack()
        let front = NSWorkspace.shared.frontmostApplication
        askLater(); await up()
        check("a question that comes later leaves \(front?.localizedName ?? "the other app") in front", !NSApp.isActive && NSWorkspace.shared.frontmostApplication == front && covered)
        await bothButtons("behind it")
        let photos = panel?.frame.size ?? .zero
        await shot("card-group-photos")
        panel?.cancel(nil); await nap(0.4)
        check("and Cancel leaves nothing behind", answer == "cancelled" && noPanel && page.subviews.count == before)
        for (place, leave, back) in [("in the Dock", { [window] in window.miniaturize(nil) }, { [window] in window.deminiaturize(nil) }), ("hidden", { NSApp.hide(nil) }, { NSApp.unhideWithoutActivation() })] as [(String, () -> Void, () -> Void)] {
            leave(); await until { !inSight }; await nap(0.3)
            askLater(); await nap(1.2)
            let waits = noPanel && answer == nil
            back(); await up()
            check("our window is \(place): the question waits, and comes when it is back", waits && answer == nil && covered)
            await bothButtons("after that")
            NSApp.activate(ignoringOtherApps: true); await nap(0.5)
            await bothButtons("in front")
            outside.pageDied(); await nap(0.4)
            check("and goes when the page behind it dies", answer == "cancelled" && noPanel && page.subviews.count == before)
        }
        window.miniaturize(nil); await until { !inSight }
        askLater(); await nap(0.4); outside.pageDied(); await nap(0.4)
        window.deminiaturize(nil); await until { inSight }; await nap(0.8)
        check("the page dies while the question waits: it never comes", answer == "cancelled" && noPanel)

        await ask()
        await shot("card")
        check("a click on Allow and on Cancel reaches the panel", under(allow) == "panel" && under(cancel) == "panel")
        await bothButtons("the first time in front")
        check("a click anywhere else on it reaches the card", [point(-400, -190), point(-60, -190), point(-60, 20), point(90, -60), point(60, 66), point(220, 32)].allSatisfy { under($0) == "card" })
        let small = panel?.frame.size ?? .zero
        check("both questions are equally large, so no line in the panel is too long for it: \(Int(small.width)) and \(Int(photos.width))", small == photos)
        window.setFrameOrigin(NSPoint(x: window.frame.minX - 40, y: window.frame.minY - 10))
        await nap(0.1); await until { covered }         // macOS says a moment later which window is where, on a busy Mac later still
        check("it moves along with the window", covered && abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2)
        window.setContentSize(NSSize(width: 960, height: 660))
        await nap(0.1); await until { covered }
        check("it stays in the middle when the window changes", abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2 && abs((panel?.frame.midY ?? 0) - window.frame.midY) < 2 && covered)
        panel?.setContentSize(NSSize(width: 900, height: 460))
        await nap(0.1); await until { covered }
        check("the card follows when macOS makes the panel larger (\(Int(small.width)) to \(Int(panel?.frame.width ?? 0)), \(covered ? "all" : "not all") under it)", (panel?.frame.width ?? 0) > small.width && covered)
        await bothButtons("in the larger one")
        await shot("card-larger")
        window.setContentSize(NSSize(width: 1180, height: 800))
        check("the window cannot be closed meanwhile", window.standardWindowButton(.closeButton)?.isEnabled == false)
        panel?.cancel(nil)
        await nap(0.4)
        check("Cancel leaves nothing behind", answer == "cancelled" && panel == nil && NSApp.windows.filter(\.isVisible).count == 1 && page.subviews.count == before && window.standardWindowButton(.closeButton)?.isEnabled == true)
        // When macOS cannot open its panel, it says so itself, and the answer is there before begin() is back
        let begin = class_getInstanceMethod(NSOpenPanel.self, #selector(NSSavePanel.begin(completionHandler:)))!
        let real = method_setImplementation(begin, imp_implementationWithBlock({ _, done in done(NSApplication.ModalResponse.cancel.rawValue) } as @convention(block) (NSSavePanel, @convention(block) (Int) -> Void) -> Void))
        for later in [false, true] {
            answer = nil
            Task { answer = await outside.choose(folder, Bridge.texts, later: later)?.lastPathComponent ?? "cancelled" }
            await until { answer != nil }; await nap(0.3)
            check("macOS cannot open its panel: nothing is left over the page", answer == "cancelled" && page.subviews.count == before && window.standardWindowButton(.closeButton)?.isEnabled == true && NSApp.windows.filter(\.isVisible).count == 1)
        }
        method_setImplementation(begin, real)
        window.orderOut(nil)
        person?.activate(options: [])
        await nap(0.2)
    }

    /// Somebody is using this Mac: then nothing here proves anything
    private func undisturbed(_ so: Bool...) { if so.contains(false) { print("something else came to the front, stopped"); exit(3) } }
    private func click(_ p: NSPoint, behind: Bool = false) async {
        undisturbed(NSApp.isActive || behind, under(p) != "nothing of ours")
        let q = CGPoint(x: p.x, y: NSScreen.screens[0].frame.height - p.y)
        for type in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] { CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: q, mouseButton: .left)!.post(tap: .cghidEventTap); await nap(0.06) }
        await nap(0.25)
    }
    private func press(_ keys: (CGKeyCode, CGEventFlags)...) async {
        undisturbed(NSApp.isActive)
        for (key, with) in keys {
            for down in [true, false] { let e = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)!; e.flags = with; e.post(tap: .cghidEventTap) }
            await nap(0.12)
        }
        await nap(0.2)
    }

    private func withThePointer() async {
        let before = NSWorkspace.shared.frontmostApplication, pointer = CGEvent(source: nil)!.location
        // The person went to another app during the counting, and this window can still be seen
        await stepBack()
        askLater(); await up()
        let alone = !NSApp.isActive
        var clicks = 0
        while answer == nil, clicks < 3 { await click(allow, behind: true); await nap(0.3); clicks += 1 }
        check("another app is in front: it stays there, and Allow allows with click number \(clicks)", alone && clicks < 3 && answer == folder.lastPathComponent)
        window.makeKeyAndOrderFront(nil)
        await ask()
        await bothButtons("in front")
        await shot("card-in-front")
        await click(point(-400, -190))
        await click(NSPoint(x: window.frame.minX + 60, y: window.frame.minY + 60))
        check("a click on the card, or beside it, does nothing", answer == nil && pieces == 2)
        await press((53, []))
        check("Esc cancels, also after that click: \(answer ?? "no answer")", answer == "cancelled")
        for (name, key, with) in [("down", 125, []), ("cmd-up", 126, .maskCommand), ("cmd-D", 2, .maskCommand)] as [(String, CGKeyCode, CGEventFlags)] {
            await ask(); await press((key, with))
            check("\(name) picks \(panel?.url?.lastPathComponent ?? "-") in the list, and so the card goes and the window says so", panel != nil && panel?.url?.lastPathComponent != folder.lastPathComponent && pieces == 0 && panel?.message == Bridge.texts.other)
            panel?.cancel(nil); await nap(0.2)
        }
        await ask(); await press((48, []), (1, [])); await nap(0.5)
        check("tab and S: the card is there as long as the folder is (\(panel?.url?.lastPathComponent ?? "none"))", panel != nil && (pieces == 2) == (panel?.url?.lastPathComponent == folder.lastPathComponent))
        panel?.cancel(nil); await nap(0.2)
        await ask(); await press((3, .maskCommand), (1, [])); await until { pieces == 0 }; await nap(0.2)
        check("something typed into the search field: Allow is off, so the card goes and the window says so", panel != nil && panel?.url == nil && pieces == 0 && panel?.message == Bridge.texts.other)
        for _ in 1...6 where answer == nil { await press((53, [])); await nap(0.4) }       // one each for the suggestions, the search and the window
        check("and Esc leads out of it: \(answer ?? "no answer")", answer == "cancelled")
        panel?.cancel(nil); await nap(0.2)
        await ask(); await press((36, []))
        check("Return allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        await ask(); await click(allow)
        check("Allow allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        askLater(); await up()                          // as in the app when the person stays: the second question after the first
        await bothButtons("in the second question")
        await click(allow)
        check("and there Allow allows too: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        await ask(); await click(cancel)
        check("Cancel cancels: \(answer ?? "no answer")", answer == "cancelled")
        await ask(); await click(point(-70, 31))
        check("See the folder takes the card away", answer == nil && pieces == 0)
        // No picture of it: its sidebar is that of this Mac. A new size keeps its middle, or its left edge, but does not bring it back
        panel?.setFrameOrigin(NSPoint(x: (panel?.frame.minX ?? 0) + 40, y: (panel?.frame.minY ?? 0) - 30)); panel?.setContentSize(NSSize(width: 900, height: 460)); await nap(0.3)
        check("and then it is a window like any other", abs((panel?.frame.midX ?? 0) - window.frame.midX) > 20 && (panel?.frame.width ?? 0) > 890)
        panel?.cancel(nil); await nap(0.2)

        // A macOS that minds the card would turn Allow off. For the app that is the same as a click just below the button: the panel gets it,
        // and nothing happens. Not to be tried with a mask over the panel, because then the click comes here by another way
        let below = { [self] in point(60, 8) }
        await ask(); await click(point(1, 200)); await click(point(1, 200)); await click(below()); await nap(1.8)
        check("clicks on the edge, and one that Allow does not answer, leave the card", answer == nil && pieces == 2)
        await click(below())
        check("after a second one it is still there for a moment", answer == nil && pieces == 2)
        await nap(1.6)
        check("and then goes by itself", answer == nil && pieces == 0)
        await click(allow)
        check("so that Allow works: \(answer ?? "no answer")", answer == folder.lastPathComponent)

        await ask()
        window.miniaturize(nil); await nap(1.2); window.deminiaturize(nil); await nap(1.2); undisturbed(NSApp.isActive)
        check("after a trip to the Dock: still there, in its place, and Allow is blue", panel?.isKeyWindow == true && pieces == 2 && under(allow) == "panel" && under(point(-400, -190)) == "card")
        window.toggleFullScreen(nil); await nap(1.6); undisturbed(NSApp.isActive)
        await bothButtons("in full screen")
        check("full screen with the question open: in the middle, and Allow is blue", panel?.isKeyWindow == true && abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2 && abs((panel?.frame.midY ?? 0) - window.frame.midY) < 2 && under(allow) == "panel" && under(point(-400, -190)) == "card")
        await shot("card-full-screen")
        panel?.cancel(nil); await nap(0.3)
        await ask()
        check("opened in full screen: the same", window.styleMask.contains(.fullScreen) && panel?.isOnActiveSpace == true && under(allow) == "panel" && under(point(-400, -190)) == "card")
        await click(allow)
        check("and Allow allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        window.toggleFullScreen(nil); await nap(1.3)

        // The person is in another space. A window of this test that fills the screen stands in for their app
        let film = Outside.realWindow(for: NSTextField(labelWithString: "This is only a test."))
        film.collectionBehavior = .fullScreenPrimary
        film.makeKeyAndOrderFront(nil); film.toggleFullScreen(nil); await until { !inSight }; await nap(1.2)
        askLater(); await nap(1.5)
        let quiet = film.isOnActiveSpace && film.isKeyWindow && noPanel && answer == nil
        film.toggleFullScreen(nil); await nap(1.3); film.orderOut(nil); await up()
        check("in another space nothing happens, and back here the question comes", quiet && answer == nil && covered)
        await bothButtons("then")
        await click(allow)
        check("and Allow allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)

        CGWarpMouseCursorPosition(pointer)
        window.orderOut(nil)
        before?.activate(options: [])
        await nap(0.2)
    }
}
