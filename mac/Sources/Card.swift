import AppKit
import SwiftUI

/// The question for a folder, made as simple as the one for Contacts.
///
/// macOS lets an app into the Messages folder only when a person confirms that folder in an open panel, and such a panel looks like
/// a Finder window full of odd files. So a card lies over it. The card says what is asked, and leaves free only the panel's own two
/// buttons, Cancel and Allow. The click is still a click on the real panel: nothing here can press that button, and "See the
/// folder" takes the card away.
///
/// What was tried and does not work (macOS 27.0.1): hiding the list inside the panel, because macOS then turns Allow off for good.
/// And the panel as a sheet: it fades away after the card, so that the list flashes up at the end.
@MainActor
final class Card {
    /// title: a line of the big question each. panel: what the panel itself says, for whoever looks under the card. other: the same
    /// once another folder is picked there, or none.
    struct Words { let title: [String], text: String, click: String, panel: String, other: String }

    static let size = NSSize(width: 812, height: 378)       // no open panel gets narrower than this on macOS 27
    static let buttons = NSSize(width: 212, height: 62)     // what stays free, at the bottom right: there they are on every macOS

    private let panel: NSOpenPanel, words: Words, window: NSWindow, folder: String?
    private var paper: [NSWindow] = [], veil: NSView?, clicks: Any?, list: Timer?, notes: [NSObjectProtocol] = [], seen = false, tries = 0, last = 0.0

    init(_ panel: NSOpenPanel, for folder: URL, _ words: Words, over window: NSWindow) {
        self.panel = panel; self.words = words; self.window = window; self.folder = Self.path(folder)
        panel.message = words.panel
        panel.appearance = NSAppearance(named: .aqua)       // white, so that the buttons sit on the same paper
        panel.animationBehavior = .none
    }

    /// The folder the person allowed, or nil
    func ask() async -> URL? {
        await withCheckedContinuation { done in
            var over = false
            panel.alphaValue = 0                            // until the card is in its place
            // Before it opens: then macOS makes it wider by itself if a line of its text needs that. Set afterwards, the size can be
            // too small for what is inside, and Allow is cut off
            panel.setContentSize(Self.size)
            panel.begin { [self] answer in
                over = true
                lift()
                notes.forEach(NotificationCenter.default.removeObserver)
                veil?.removeFromSuperview()
                window.standardWindowButton(.closeButton)?.isEnabled = true
                done.resume(returning: answer == .OK ? panel.url : nil)
            }
            if !over { put() }                              // over already: macOS could not open it. Nothing would take the card away again
        }
    }

    private func put() {
        window.standardWindowButton(.closeButton)?.isEnabled = false
        window.addChildWindow(panel, ordered: .above)       // so that it moves along

        // The page behind has nothing to say now, and must not get any clicks
        let veil = Veil(frame: window.contentView!.bounds)
        veil.autoresizingMask = [.width, .height]
        window.contentView!.addSubview(veil)
        self.veil = veil

        // Two pieces around the buttons, so that no window of ours is above those
        paper = [sheet(Question(words: words), [.layerMinXMaxYCorner, .layerMaxXMaxYCorner]), sheet(Beside { [weak self] in self?.lift() }, [.layerMinXMinYCorner])]
        place()
        paper.forEach { panel.addChildWindow($0, ordered: .above) }
        watchTheList()
        watchAllow()
        // A click beside the card gives the keyboard to the window behind. The panel takes it back, for Return and Esc
        note(NSWindow.didBecomeKeyNotification, window) { $0.panel.makeKey() }
        note(NSWindow.didResizeNotification, window) { $0.place() }
        note(NSWindow.didResizeNotification, panel) { $0.place() }
        panel.alphaValue = 1                                // only now, and at once: half transparent, the list would shine through
        NSAnimationContext.runAnimationGroup({ $0.duration = 0.16; veil.animator().alphaValue = 1 }, completionHandler: nil)
    }

    /// The panel in the middle of the window, and the card on the panel
    private func place() {
        guard !paper.isEmpty else { return }                // without the card it is a window like any other
        let around = window.frame, free = Self.buttons
        panel.setFrameOrigin(NSPoint(x: (around.midX - panel.frame.width / 2).rounded(), y: (around.midY - panel.frame.height / 2).rounded()))
        let f = panel.frame
        for (piece, frame) in zip(paper, [NSRect(x: f.minX, y: f.minY + free.height, width: f.width, height: f.height - free.height),
                                          NSRect(x: f.minX, y: f.minY, width: f.width - free.width, height: free.height)]) { piece.setFrame(frame, display: true) }
    }

    private func note(_ name: Notification.Name, _ of: NSWindow, _ then: @escaping @MainActor (Card) -> Void) {
        notes.append(NotificationCenter.default.addObserver(forName: name, object: of, queue: .main) { [weak self] _ in MainActor.assumeIsolated { self.map(then) } })
    }

    private func sheet(_ view: some View, _ corners: CACornerMask) -> NSWindow {
        let piece = NSWindow(contentRect: NSRect(origin: .zero, size: Self.size), styleMask: .borderless, backing: .buffered, defer: false)
        piece.isReleasedWhenClosed = false
        piece.isOpaque = false
        piece.backgroundColor = .clear
        piece.appearance = NSAppearance(named: .aqua)
        piece.animationBehavior = .none
        let paper = NSView(frame: NSRect(origin: .zero, size: Self.size)), host = NSHostingView(rootView: view)
        paper.wantsLayer = true
        paper.layer!.backgroundColor = .white
        paper.layer!.maskedCorners = corners
        paper.layer!.masksToBounds = true
        if #available(macOS 26, *) { paper.layer!.cornerRadius = 16 } else { paper.layer!.cornerRadius = 10 }       // as the panel's own
        host.sizingOptions = []
        host.frame = paper.bounds
        host.autoresizingMask = [.width, .height]
        paper.addSubview(host)
        piece.contentView = paper
        return piece
    }

    /// The list under the card still listens to the keyboard, and its keys do not pass through this app. An arrow key picks another
    /// folder there. Then the card goes, because nobody should allow what they cannot see.
    private func watchTheList() {
        let start = Date()
        list = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {      // macOS reports only some of the changes, so this looks by itself
                guard let self else { return }
                if self.window.isKeyWindow { self.panel.makeKey() }     // after the Dock or full screen
                let now = Self.path(self.panel.url)
                if now == self.folder { self.seen = true; return }
                // None at all: something was typed into the search field, and Allow is off. Or the list is not there yet
                guard now == nil ? self.seen : Date().timeIntervalSince(start) > 0.5 else { return }
                self.panel.message = self.words.other
                self.lift()
            }
        }
    }

    /// Should Allow ever do nothing, because another macOS minds the card, then the card goes too and leaves the plain panel. Not after
    /// the first click: that one may only have brought the app to the front.
    private func watchAllow() {
        clicks = NSEvent.addLocalMonitorForEvents(matching: .leftMouseUp) { [weak self] event in
            // The click goes to the process that draws the panel. What arrives here is a stand-in for it, always in the middle of the
            // panel, so only the pointer tells where it was. And it arrives twice or more, all within a few milliseconds
            if let self, event.window === self.panel, NSRect(x: self.panel.frame.maxX - Self.buttons.width / 2, y: self.panel.frame.minY, width: Self.buttons.width / 2, height: Self.buttons.height).contains(NSEvent.mouseLocation) {
                if event.timestamp - self.last > 0.5 { self.tries += 1; self.last = event.timestamp }
                if self.tries > 1 { DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.lift() } }
            }
            return event
        }
    }

    private static func path(_ url: URL?) -> String? { url?.resolvingSymlinksInPath().standardizedFileURL.path }

    /// Takes the card away. What is left is the panel as macOS draws it.
    private func lift() {
        list?.invalidate()
        clicks.map(NSEvent.removeMonitor)
        clicks = nil
        paper.forEach { panel.removeChildWindow($0); $0.orderOut(nil) }
        paper = []
    }
}

/// Plain colour over the page
private final class Veil: NSView {
    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer!.backgroundColor = NSColor(Color.violet).cgColor
        alphaValue = 0
    }
    required init?(coder: NSCoder) { nil }
    override func mouseDown(with event: NSEvent) {}
    override func rightMouseDown(with event: NSEvent) {}
    override func scrollWheel(with event: NSEvent) {}
}

// MARK: what is on it. The colours and the bubbles are those of web/app.css.

private extension Color {
    static let cobalt = Color(.sRGB, red: 0.169, green: 0.294, blue: 1), violet = Color(.sRGB, red: 0.42, green: 0.169, blue: 1), lime = Color(.sRGB, red: 0.831, green: 1, blue: 0.227)
    static let ink = Color(.sRGB, red: 0.055, green: 0.055, blue: 0.063), cream = Color(.sRGB, red: 1, green: 0.953, blue: 0.878)
}

/// The app asks in a chat, and the reply is the real button
struct Question: View {
    let words: Card.Words
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var here = false
    @State private var down = false

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(alignment: .bottom, spacing: 26) {
                Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 92, height: 92).accessibilityHidden(true)
                VStack(alignment: .leading, spacing: -25) { ForEach(words.title, id: \.self) { Text($0).font(.system(size: 88, weight: .black)).tracking(-4.6) } }
                    .foregroundColor(.cream).fixedSize()
                    .padding(EdgeInsets(top: 10, leading: 30, bottom: 18, trailing: 38))
                    .background(Bubble().fill(Color.cobalt))
                    .scaleEffect(here || still ? 1 : 0.2, anchor: .bottomLeading)
                    .accessibilityElement(children: .combine).accessibilityAddTraits(.isHeader)
            }
            HStack(alignment: .top, spacing: 14) {
                Text(words.text).font(.system(size: 17, weight: .semibold)).tracking(-0.2).lineSpacing(2).foregroundColor(.ink.opacity(0.66)).fixedSize()
                Spacer(minLength: 0)
                Text(words.click).font(.system(size: 22, weight: .heavy)).tracking(-0.6).foregroundColor(.ink).fixedSize().padding(.top, 9)
                Image(systemName: "arrow.down").font(.system(size: 22, weight: .black)).foregroundColor(.ink)
                    .frame(width: 44, height: 44).background(Circle().fill(Color.lime)).offset(y: down ? 6 : -2).accessibilityHidden(true)
            }
            .padding(.leading, 122).padding(.trailing, 38)  // the arrow stands above Allow
        }
        .padding(.leading, 30).padding(.top, 30)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .onAppear {
            guard !still else { return }
            withAnimation(.spring(response: 0.42, dampingFraction: 0.62).delay(0.08)) { here = true }
            withAnimation(.easeInOut(duration: 0.55).repeatForever(autoreverses: true).delay(0.6)) { down = true }
        }
    }
}

/// Left of the buttons
private struct Beside: View {
    let show: () -> Void
    var body: some View {
        Button("See the folder", action: show).buttonStyle(.plain).font(.system(size: 13, weight: .semibold)).foregroundColor(.ink.opacity(0.6))
            .padding(.leading, 34).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
    }
}

/// A chat bubble with its tail at the bottom left
private struct Bubble: Shape {
    func path(in r: CGRect) -> Path {
        let round: CGFloat = 38, tail: CGFloat = 18
        var p = Path()
        p.move(to: CGPoint(x: r.minX - tail, y: r.maxY))
        p.addArc(center: CGPoint(x: r.minX - tail, y: r.maxY - tail), radius: tail, startAngle: .degrees(90), endAngle: .degrees(0), clockwise: true)
        p.addArc(tangent1End: CGPoint(x: r.minX, y: r.minY), tangent2End: CGPoint(x: r.midX, y: r.minY), radius: round)
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: r.minY), tangent2End: CGPoint(x: r.maxX, y: r.midY), radius: round)
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: r.maxY), tangent2End: CGPoint(x: r.midX, y: r.maxY), radius: round)
        p.closeSubpath()
        return p
    }
}
