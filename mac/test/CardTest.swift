import AppKit
import ScreenCaptureKit

/// See card.sh. The app's own Outside.choose, with a real open panel, on an invented folder.
@main @MainActor
final class CardTest: NSObject, NSApplicationDelegate {
    private let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true), live = CommandLine.arguments.contains("live")
    private let shots = ProcessInfo.processInfo.environment["SHOTS"].map { URL(fileURLWithPath: $0, isDirectory: true) }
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
    private var pieces: Int { panel?.childWindows?.count ?? 0 }
    private func check(_ what: String, _ ok: Bool) { print(ok ? "ok     " + what : "WRONG  " + what); if !ok { bad += 1 } }
    private func nap(_ seconds: Double) async { try? await Task.sleep(nanoseconds: UInt64(seconds * 1e9)) }

    private func ask(_ words: Card.Words? = nil) async {
        answer = nil
        Task { answer = await outside.choose(folder, words ?? Bridge.texts)?.lastPathComponent ?? "cancelled" }
        await nap(0.8)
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

    private func shot(_ name: String) async {
        guard let shots, let all = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false), let app = all.applications.first(where: { $0.processID == getpid() }) else { return }
        let how = SCStreamConfiguration(), f = window.frame
        how.sourceRect = CGRect(x: f.minX, y: NSScreen.screens[0].frame.height - f.maxY, width: f.width, height: f.height)
        how.width = Int(f.width * 1.5); how.height = Int(f.height * 1.5); how.showsCursor = false
        guard let image = try? await SCScreenshotManager.captureImage(contentFilter: SCContentFilter(display: all.displays[0], including: [app], exceptingWindows: []), configuration: how) else { return }
        try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: shots.appendingPathComponent(name + ".png"))
    }

    // MARK: the two tests

    private func inTheBackground() async {
        let before = page.subviews.count
        await ask()
        await shot("card")
        check("a click on Allow and on Cancel reaches the panel", under(allow) == "panel" && under(cancel) == "panel")
        check("a click anywhere else on it reaches the card", [point(-400, -190), point(-60, -190), point(-60, 20), point(90, -60), point(60, 66), point(220, 32)].allSatisfy { under($0) == "card" })
        window.setFrameOrigin(NSPoint(x: window.frame.minX - 40, y: window.frame.minY - 10))
        await nap(0.3)
        check("it moves along with the window", under(allow) == "panel" && abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2)
        let small = panel?.frame.size ?? .zero, covered = { [self] in [point(-400, -190), point(-60, -190), point(-60, 20), point(90, -60), point(60, 66), point(220, 32), point(4, -30)].allSatisfy { under($0) == "card" } && under(allow) == "panel" && under(cancel) == "panel" }
        window.setContentSize(NSSize(width: 960, height: 660))
        await nap(0.3)
        check("it stays in the middle when the window changes", abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2 && abs((panel?.frame.midY ?? 0) - window.frame.midY) < 2 && covered())
        panel?.setContentSize(NSSize(width: 900, height: 460))
        await nap(0.3)
        check("the card follows when macOS makes the panel larger", (panel?.frame.width ?? 0) > small.width && covered())
        await shot("card-larger")
        window.setContentSize(NSSize(width: 1180, height: 800))
        check("the window cannot be closed meanwhile", window.standardWindowButton(.closeButton)?.isEnabled == false)
        panel?.cancel(nil)
        await nap(0.4)
        check("Cancel leaves nothing behind", answer == "cancelled" && panel == nil && NSApp.windows.filter(\.isVisible).count == 1 && page.subviews.count == before && window.standardWindowButton(.closeButton)?.isEnabled == true)
        await ask(Bridge.groupPhotos)
        await shot("card-group-photos")
        panel?.cancel(nil)
        await nap(0.3)
    }

    private func click(_ p: NSPoint) async {
        guard NSApp.isActive, under(p) != "nothing of ours" else { print("something else came to the front, stopped"); exit(3) }
        let q = CGPoint(x: p.x, y: NSScreen.screens[0].frame.height - p.y)
        for type in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] { CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: q, mouseButton: .left)!.post(tap: .cghidEventTap); await nap(0.06) }
        await nap(0.25)
    }
    private func press(_ keys: (CGKeyCode, CGEventFlags)...) async {
        guard NSApp.isActive else { print("something else came to the front, stopped"); exit(3) }
        for (key, with) in keys {
            for down in [true, false] { let e = CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)!; e.flags = with; e.post(tap: .cghidEventTap) }
            await nap(0.12)
        }
        await nap(0.2)
    }

    private func withThePointer() async {
        let before = NSWorkspace.shared.frontmostApplication, pointer = CGEvent(source: nil)!.location
        window.makeKeyAndOrderFront(nil)
        await ask()
        await shot("card-in-front")
        await click(point(-400, -190))
        await click(NSPoint(x: window.frame.minX + 60, y: window.frame.minY + 60))
        check("a click on the card, or beside it, does nothing", answer == nil && pieces == 2)
        await press((53, []))
        check("Esc cancels, also after that click: \(answer ?? "no answer")", answer == "cancelled")
        for (name, key, with) in [("down", 125, []), ("cmd-up", 126, .maskCommand), ("cmd-D", 2, .maskCommand)] as [(String, CGKeyCode, CGEventFlags)] {
            await ask(); await press((key, with))
            check("\(name) picks \(panel?.url?.lastPathComponent ?? "-") in the list, and so the card goes", panel?.url?.lastPathComponent != folder.lastPathComponent && pieces == 0)
            panel?.cancel(nil); await nap(0.2)
        }
        await ask(); await press((48, []), (1, [])); await nap(0.5)
        check("a key that picks nothing leaves the card", pieces == 2)
        panel?.cancel(nil); await nap(0.2)
        await ask(); await press((36, []))
        check("Return allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        await ask(); await click(allow)
        check("Allow allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        await ask(); await click(cancel)
        check("Cancel cancels: \(answer ?? "no answer")", answer == "cancelled")
        await ask(); await click(point(-70, 31))
        check("See the folder takes the card away", answer == nil && pieces == 0)
        await shot("card-taken-away")
        panel?.cancel(nil); await nap(0.2)

        // A macOS that turns Allow off because of the card. This mask is what makes macOS 27 do it
        await ask()
        let mask = CALayer()
        mask.frame = CGRect(origin: .zero, size: Card.buttons); mask.backgroundColor = .black
        panel?.contentView?.layer?.mask = mask
        await nap(0.4); panel?.cancel(nil); await nap(0.2)
        answer = nil; Task { answer = await outside.choose(folder, Bridge.texts)?.lastPathComponent ?? "cancelled" }
        for _ in 0..<50 where panel == nil { await nap(0.01) }
        panel?.contentView?.layer?.mask = mask
        await nap(0.8); await click(allow)
        check("when Allow does nothing, the card is still there for a moment", answer == nil && pieces == 2)
        panel?.contentView?.layer?.mask = nil
        await nap(1.6)
        check("and then goes by itself", answer == nil && pieces == 0)
        await click(allow)
        check("so that Allow works after all: \(answer ?? "no answer")", answer == folder.lastPathComponent)

        await ask()
        window.miniaturize(nil); await nap(1.2); window.deminiaturize(nil); await nap(1.2)
        check("after a trip to the Dock: still there, in its place, and Allow is blue", panel?.isKeyWindow == true && pieces == 2 && under(allow) == "panel" && under(point(-400, -190)) == "card")
        window.toggleFullScreen(nil); await nap(1.6)
        check("full screen with the question open: in the middle, and Allow is blue", panel?.isKeyWindow == true && abs((panel?.frame.midX ?? 0) - window.frame.midX) < 2 && abs((panel?.frame.midY ?? 0) - window.frame.midY) < 2 && under(allow) == "panel" && under(point(-400, -190)) == "card")
        await shot("card-full-screen")
        panel?.cancel(nil); await nap(0.3)
        await ask()
        check("opened in full screen: the same", window.styleMask.contains(.fullScreen) && panel?.isOnActiveSpace == true && under(allow) == "panel" && under(point(-400, -190)) == "card")
        await click(allow)
        check("and Allow allows: \(answer ?? "no answer")", answer == folder.lastPathComponent)
        window.toggleFullScreen(nil); await nap(1.3)

        CGWarpMouseCursorPosition(pointer)
        window.orderOut(nil)
        before?.activate(options: [])
        await nap(0.2)
    }
}
