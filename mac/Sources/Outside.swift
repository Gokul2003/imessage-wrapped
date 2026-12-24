import AppKit
import UniformTypeIdentifiers
import WebKit

/// Everything that asks the person something, or touches this Mac outside the app: the window, the panels, Contacts, Settings.
/// It is all in one class so that the self test can put an invented Mac in its place (test/SelfTest.swift, which is compiled
/// into the test build only: the app people get has no trace of it).
@MainActor
class Outside: NSObject {
    static let name = "Year in Yap"
    var window: NSWindow?
    private var question: NSOpenPanel?, gone = 0            // gone: how many times the page was stopped

    // MARK: what the app finds

    var messages: URL { Messages.home }
    var temporary: URL { FileManager.default.temporaryDirectory }

    /// Told to the page when it starts
    var hello: [String: Any] {
        let os = ProcessInfo.processInfo.operatingSystemVersion
        return ["os": [os.majorVersion, os.minorVersion]]
    }

    func remembers(_ what: String) -> Bool { UserDefaults.standard.bool(forKey: what) }
    func remember(_ what: String, _ yes: Bool) { yes ? UserDefaults.standard.set(true, forKey: what) : UserDefaults.standard.removeObject(forKey: what) }

    // MARK: the window

    func open(_ web: WKWebView) {
        window = Self.realWindow(for: web)
        window!.setFrameAutosaveName("main")
        window!.makeKeyAndOrderFront(nil)
        NSApp.mainMenu = Self.menu()
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Also built, but never shown, by the self test
    static func realWindow(for view: NSView) -> NSWindow {
        let room = NSScreen.main?.visibleFrame.size ?? view.frame.size
        view.setFrameSize(NSSize(width: min(1180, room.width - 40), height: min(800, room.height - 40)))
        let window = NSWindow(contentRect: view.frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: true)
        window.title = name
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.backgroundColor = NSColor(srgbRed: 1, green: 0.353, blue: 0.235, alpha: 1)
        window.contentMinSize = NSSize(width: 960, height: 660)
        window.isReleasedWhenClosed = false
        window.contentView = view
        window.center()
        return window
    }

    static func menu() -> NSMenu {
        let bar = NSMenu()
        func add(_ title: String, _ items: [NSMenuItem]) {
            let top = NSMenuItem(), menu = NSMenu(title: title)
            items.forEach(menu.addItem); top.submenu = menu; bar.addItem(top)
        }
        func item(_ title: String, _ action: Selector, _ key: String = "") -> NSMenuItem { NSMenuItem(title: title, action: action, keyEquivalent: key) }
        let screen = item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f")
        screen.keyEquivalentModifierMask = [.command, .control]
        add(name, [item("About \(name)", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), .separator(),
                   item("Hide \(name)", #selector(NSApplication.hide(_:)), "h"), .separator(), item("Quit \(name)", #selector(NSApplication.terminate(_:)), "q")])
        add("Window", [item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"), screen, item("Close", #selector(NSWindow.performClose(_:)), "w")])
        return bar
    }

    func quit() { NSApp.terminate(nil) }
    /// The page that asked is not there any more, so its question goes too
    func pageDied() { gone += 1; question?.cancel(nil) }

    // MARK: questions

    func contacts() async -> Data? { await People.cards() }

    /// The one click. The panel opens inside the folder with nothing else picked, so its button means this folder. See Card.
    /// later: some time after the last click in this app. The person may be typing in another one by now, and there Return must not
    /// become a yes. So this does not come to the front, and the icon in the Dock hops once. If our window is out of sight (another
    /// space, the Dock, hidden), the question waits until it is back: the panel would come up without it.
    func choose(_ folder: URL, _ words: Card.Words, later: Bool = false) async -> URL? {
        if later {
            let page = gone
            NSApp.requestUserAttention(.informationalRequest)
            var seen = 0                                    // three times in a row, so not in the middle of a swipe from another space
            while page == gone, seen < 3 {
                try? await Task.sleep(nanoseconds: 200_000_000)
                seen = window!.occlusionState.contains(.visible) ? seen + 1 : 0
            }
            guard page == gone else { return nil }
        }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.canCreateDirectories = false
        panel.showsHiddenFiles = true
        panel.directoryURL = folder
        panel.title = words.title.joined(separator: " ")    // not drawn on macOS 27, but VoiceOver reads it out
        panel.prompt = "Allow"
        question = panel
        defer { question = nil }
        if !later { NSApp.activate(ignoringOtherApps: true) }
        return await Card(panel, for: folder, words, over: window!).ask()
    }

    func save(_ name: String, _ data: Data) async -> Bool {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.allowedContentTypes = [.png]
        panel.directoryURL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        let answer = window == nil ? await panel.begin() : await panel.beginSheetModal(for: window!)
        guard answer == .OK, let url = panel.url else { return false }
        return (try? data.write(to: url, options: .atomic)) != nil
    }

    func showInFinder(_ file: URL) { NSWorkspace.shared.activateFileViewerSelecting([file]) }

    // MARK: Full Disk Access, only when macOS does not accept the panel

    /// macOS 27.3 no longer opens the right list from this address, only Privacy & Security. The page says what to click there.
    func openSettings() { NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles")!) }

    /// macOS can give a new permission only to processes started after it. A second copy of this program finds out.
    func freshProcessCanRead() async -> Bool {
        await Task.detached {
            let probe = Process()
            probe.executableURL = Bundle.main.executableURL
            probe.arguments = ["--can-read"]
            guard (try? probe.run()) != nil else { return false }
            probe.waitUntilExit()
            return probe.terminationStatus == 0
        }.value
    }

    func restart() {
        let how = NSWorkspace.OpenConfiguration()
        how.createsNewApplicationInstance = true
        NSWorkspace.shared.openApplication(at: Bundle.main.bundleURL, configuration: how) { app, _ in
            if app != nil { DispatchQueue.main.async { NSApp.terminate(nil) } }
        }
    }
}
