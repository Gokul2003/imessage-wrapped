import SwiftUI

/// From "on your Mac, type this" to the story. One thing at a time, each on a screen of its own.
struct ConnectView: View {
    @State private var connector: Connector
    let back: () -> Void
    let done: () -> Void
    @State private var showsSetup = false
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.openURL) private var openURL

    init(save: @escaping (Data) throws -> Void, back: @escaping () -> Void, done: @escaping () -> Void) {
        _connector = State(initialValue: Connector(step: Launch.step ?? .looking, save: save))
        self.back = back
        self.done = done
    }

    var body: some View {
        ZStack {
            switch connector.step {
            case .looking: Looking(isSlow: connector.isSlow) { showsSetup = true }.transition(.opacity)
            case .choosing(let names): Choosing(names: names, choose: connector.choose).transition(.opacity)
            case .number(let number, let mac): Number(number: number, mac: mac).transition(.opacity)
            case .arrived: Arrived().transition(.opacity)
            case .failed(let problem): Failed(problem: problem) { repair(problem) }.transition(.opacity)
            }
        }
        .overlay(alignment: .topLeading) {
            if connector.step != .arrived {
                HeaderButton("Back", icon: "chevron.left", action: back)
                    .foregroundStyle(Palette.cream)
                    .padding(.leading, 12)
            }
        }
        .background(Palette.cobalt)
        .animation(.easeOut(duration: 0.25), value: connector.step)
        .sheet(isPresented: $showsSetup) { SetupSheet() }
        .sensoryFeedback(trigger: connector.step) { _, step in
            switch step {
            case .number: .impact
            case .arrived: .success
            case .failed: .error
            default: nil
            }
        }
        // The person is looking at the Mac for a while
        .preference(key: KeepsAwake.self, value: true)
        .onAppear { if Launch.step == nil { connector.look() } }
        .onDisappear { connector.stop() }
        .onChange(of: scenePhase) { if scenePhase == .active, Launch.step == nil { connector.resume() } }
        .task(id: connector.step) {
            guard connector.step == .arrived else { return }
            try? await Task.sleep(for: .seconds(1.1))
            if !Task.isCancelled { done() }
        }
    }

    private func repair(_ problem: Connector.Problem) {
        if problem == .localNetworkIsOff, let settings = URL(string: UIApplication.openSettingsURLString) { openURL(settings) } else { connector.look() }
    }
}

// MARK: Screens

/// The frame they share: something big at the top, something to do or to know at the bottom.
private struct Step<Top: View, Bottom: View>: View {
    @ViewBuilder let top: (CardSpace) -> Top
    @ViewBuilder let bottom: (CardSpace) -> Bottom

    var body: some View {
        Screen(paper: Palette.cobalt, ink: Palette.cream) { Content(top: top, bottom: bottom) }
    }

    private struct Content: View {
        let top: (CardSpace) -> Top
        let bottom: (CardSpace) -> Bottom
        @Environment(\.space) private var space

        var body: some View { TopAndBottom { top(space) } bottom: { bottom(space) } }
    }
}

private struct Looking: View {
    let isSlow: Bool
    let setup: () -> Void

    var body: some View {
        Step { space in
            let room = space.size.width - 2 * space.margin
            Poster("On your\nMac, type", size: Display.size("Mac, type", room: room, most: space.unit * 19)).rises(0)
            Command(text: "./wrapped --iphone", room: room)
                .padding(.top, space.unit * 8)
                .pops(after: 0.35, from: .bottomTrailing)
            Text("in Terminal, in the imessage\u{2011}wrapped folder.")
                .words()
                .padding(.top, space.unit * 5)
                .rises(5)
            Button(action: setup) {
                Text("First time? Set up your Mac").words(.heavy).underline().frame(minHeight: 44).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .rises(6)
        } bottom: { space in
            if isSlow {
                Text("Nothing yet? Both need the same Wi-Fi, and a VPN has to be off.")
                    .words()
                    .padding(.bottom, space.unit * 4)
                    .transition(.opacity)
            }
            HStack(alignment: .bottom, spacing: space.unit * 5) {
                TypingDots(size: space.unit * 3.4)
                    .frame(width: space.unit * 24, height: space.unit * 15)
                    .background(Bubble(side: .leading, radius: space.unit * 7, tail: space.unit * 3).fill(Palette.coral))
                Text("Looking for your Mac")
                    .words(.heavy)
                    .padding(.bottom, space.unit * 3)
            }
            .pops(after: 0.9, from: .bottomLeading)
            .accessibilityElement(children: .combine)
        }
        .accessibilityIdentifier("looking")
    }
}

/// A command, as a message you sent.
private struct Command: View {
    let text: String
    let room: CGFloat

    var body: some View {
        let size = min(26, room / (CGFloat(text.count) * 0.602 + 2))
        Text(text)
            .font(.system(size: size, weight: .bold, design: .monospaced))
            .fixedSize()
            .padding(.horizontal, size)
            .padding(.vertical, size * 0.8)
            .foregroundStyle(Palette.lime)
            .background(Bubble(side: .trailing, radius: size, tail: size * 0.8, style: .hook).fill(Palette.ink))
            .frame(maxWidth: .infinity, alignment: .trailing)
    }
}

private struct Choosing: View {
    let names: [String]
    let choose: (String) -> Void

    var body: some View {
        Step { space in
            Poster("Which one\nis yours?", size: Display.size("Which one", room: space.size.width - 2 * space.margin, most: space.unit * 19)).rises(0)
        } bottom: { _ in
            VStack(spacing: 12) {
                ForEach(names, id: \.self) { name in
                    BigButton(title: name, paper: Palette.cream, ink: Palette.ink) { choose(name) }
                }
            }
            .rises(2)
        }
    }
}

private struct Number: View {
    let number: String
    let mac: String

    var body: some View {
        Step { space in
            let room = space.size.width - 2 * space.margin
            Poster("Type this\non your Mac", size: Display.size("on your Mac", room: room, most: space.unit * 16)).rises(0)
            VStack(spacing: space.unit * 3) {
                half(String(number.prefix(3)), .leading, Palette.cream, room).pops(after: 0.25, from: .bottomLeading)
                half(String(number.suffix(3)), .trailing, Palette.lime, room).pops(after: 0.45, from: .bottomTrailing)
            }
            .padding(.top, space.unit * 10)
            .accessibilityElement()
            .accessibilityLabel("The number is " + number.map(String.init).joined(separator: " "))
            .accessibilityIdentifier("number")
            .accessibilityValue(number)
        } bottom: { _ in
            Text("This is for “\(mac)”. If that is not your Mac, go back and try again.").words().rises(6)
        }
    }

    private func half(_ digits: String, _ side: Bubble.Side, _ paper: Color, _ room: CGFloat) -> some View {
        let size = room * 0.36
        return Poster(digits, size: size, digits: true)
            .padding(.horizontal, size * 0.32)
            .padding(.vertical, size * 0.28)
            .foregroundStyle(Palette.ink)
            .background(Bubble(side: side, radius: size * 0.42, tail: size * 0.16).fill(paper))
            .frame(maxWidth: .infinity, alignment: side == .leading ? .leading : .trailing)
    }
}

private struct Arrived: View {
    var body: some View {
        Screen(paper: Palette.cobalt, ink: Palette.cream) { Content() }
    }

    private struct Content: View {
        @Environment(\.space) private var space

        var body: some View {
            let size = space.unit * 26
            Poster("Got it", size: size)
                .padding(.horizontal, size * 0.4)
                .padding(.vertical, size * 0.42)
                .foregroundStyle(Palette.ink)
                .background(Bubble(side: .leading, radius: size * 0.6, tail: size * 0.24).fill(Palette.lime))
                .pops(from: .bottomLeading)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}

private struct Failed: View {
    let problem: Connector.Problem
    let action: () -> Void

    var body: some View {
        let (title, text, button) = words
        Step { space in
            let room = space.size.width - 2 * space.margin
            let size = title.split(separator: "\n").map { Display.size(String($0), room: room, most: space.unit * 19) }.min() ?? 60
            Poster(title, size: size).rises(0)
            Text(text).words(.semibold, 1.12).padding(.top, space.unit * 6).rises(1)
        } bottom: { _ in
            BigButton(title: button, paper: Palette.lime, ink: Palette.ink, action: action).rises(2)
        }
        .accessibilityIdentifier("failed")
    }

    private var words: (title: String, text: String, button: String) {
        switch problem {
        case .localNetworkIsOff: ("Let it find\nyour Mac", "Turn on Local Network for Wrapped in Settings. It is only used to reach your own Mac.", "Open Settings")
        case .lost: ("Lost your\nMac", "The connection ended. Leave ./wrapped --iphone running on your Mac and stay on the same Wi-Fi.", "Try again")
        case .refused: ("Nothing\nwas sent", "The number was not typed on your Mac, or it was another one. Run ./wrapped --iphone again.", "Try again")
        case .otherVersion: ("They don’t\nmatch", "This app and the tool on your Mac are from different versions. Get the newest of both, then try again.", "Try again")
        case .notSaved: ("Could not\nsave it", "Your iPhone could not save the story. If it is full, make some room, then try again.", "Try again")
        case .unreadable: ("Nothing\nto play", "Your Mac sent a story that this app cannot show. Get the newest version of both, then try again.", "Try again")
        }
    }
}

/// How to get the tool onto the Mac. The text can be copied here and pasted there.
private struct SetupSheet: View {
    @State private var copied = false
    @Environment(\.dismiss) private var dismiss

    static let commands = "git clone https://github.com/Gokul2003/imessage-wrapped.git\ncd imessage-wrapped\n./wrapped --iphone"

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                Poster("Set up\nyour Mac", size: 46)
                Text("Open Terminal on your Mac and paste these three lines. The first run takes a few minutes and tells you what to do.")
                    .font(.headline)
                Text(Self.commands)
                    .font(.system(.footnote, design: .monospaced, weight: .semibold))
                    .foregroundStyle(Palette.lime)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(18)
                    .background(Palette.ink, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                    .textSelection(.enabled)
                BigButton(title: copied ? "Copied. Now paste on your Mac" : "Copy") {
                    UIPasteboard.general.string = Self.commands
                    withAnimation(.snappy) { copied = true }
                }
                ShareLink(item: Self.commands) { Text("Send it to your Mac").font(.headline).frame(maxWidth: .infinity, minHeight: 44) }
                Text("With the same Apple Account on both, what you copy here can be pasted on your Mac.")
                    .font(.subheadline)
            }
            .padding(24)
            .padding(.top, 12)
        }
        .foregroundStyle(Palette.ink)
        .tint(Palette.ink)
        .background(Palette.cream)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
    }
}
