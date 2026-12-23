import SwiftUI

/// Which screen shows. With a story on the phone the app opens straight into it.
struct RootView: View {
    @State private var library: Library
    private let reading: Reading
    @State private var screen: Screen
    @State private var asksToDelete = false
    @State private var asksToCount = false
    @Environment(\.scenePhase) private var scenePhase

    enum Screen: Hashable { case welcome, reading, connect, example, story }

    init() {
        let library = Library(), reading = Launch.reading ?? .shared
        _library = State(initialValue: library)
        self.reading = reading
        let first: Screen = switch Launch.screen {
        case .welcome: .welcome
        case .example: .example
        case .connect: .connect
        case .reading: .reading
        case nil: reading.isUnderWay ? .reading : library.deck == nil ? .welcome : .story
        }
        _screen = State(initialValue: first)
    }

    var body: some View {
        ZStack {
            switch screen {
            case .welcome:
                WelcomeView { go(.reading) } mac: { go(.connect) } example: { go(.example) }.transition(.opacity)
            case .reading:
                ReadingView(reading, step: Launch.start, save: library.save) { go(library.deck == nil ? .welcome : .story) } done: { go(.story) }
                    .transition(.opacity)
            case .connect:
                ConnectView(save: library.save) { go(library.deck == nil ? .welcome : .story) } done: {
                    Task {
                        // The Mac knows more. What the phone has read so far must not take the place of its story
                        await reading.forget()
                        go(.story)
                    }
                }
                .transition(.opacity)
            case .example:
                if let deck = Library.example {
                    StoryView(deck, tag: "Example", startAt: Launch.card) {
                        HeaderButton("Close the example", icon: "xmark") { go(library.deck == nil ? .welcome : .story) }
                    }
                    .transition(.move(edge: .bottom))
                }
            case .story:
                if let deck = library.deck {
                    StoryView(deck, tag: deck.story.periodLabel ?? "Wrapped", startAt: Launch.card, isCovered: asksToDelete || asksToCount) { menu }
                        .transition(.opacity)
                }
            }
        }
        .background(Palette.ink)
        .overlay {
            // No names in the app switcher. iOS takes its picture early, so this must not wait for the background.
            if screen == .story, scenePhase != .active { Cover() }
        }
        .onPreferenceChange(KeepsAwake.self) { UIApplication.shared.isIdleTimerDisabled = $0 }
        .onChange(of: scenePhase) {
            guard scenePhase == .active else { return }
            reading.isBack()
            guard screen == .welcome, Launch.screen == nil else { return }
            library.reload()
            if reading.isUnderWay { screen = .reading } else if library.deck != nil { screen = .story }
        }
        // The shortcut can also be started in Apple's app
        .onChange(of: reading.starts) { if screen != .reading { go(.reading) } }
        // It is ready, and somebody looks at something else or just comes back
        .onChange(of: reading.phase == .complete && scenePhase == .active && screen != .reading && screen != .connect) { _, isReady in
            if isReady { go(.reading) }
        }
        .onOpenURL { if $0.scheme == Shortcut.scheme { reading.hasFailed() } }
        .confirmationDialog("Delete your Wrapped from this iPhone?", isPresented: $asksToDelete, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                Task {
                    await reading.forget()
                    go(.welcome)
                    library.delete()
                }
            }
        } message: {
            Text("Your messages stay as they are. You can always make it again.")
        }
        .confirmationDialog("Count \(String(ReadingPlan().year)) on this iPhone?", isPresented: $asksToCount, titleVisibility: .visible) {
            Button("Count") { go(.reading) }
        } message: {
            Text("This takes a few minutes. Then the new story takes the place of this one.")
        }
    }

    private var menu: some View {
        Menu {
            Button("Count again", systemImage: "arrow.clockwise") { if reading.isUnderWay { go(.reading) } else { asksToCount = true } }
            Button("Get it from a Mac", systemImage: "macbook.and.iphone") { go(.connect) }
            Button("See the example", systemImage: "play.rectangle") { go(.example) }
            Button("Delete from this iPhone", systemImage: "trash", role: .destructive) { asksToDelete = true }
        } label: {
            Image(systemName: "ellipsis")
                .font(.system(size: 18, weight: .black))
                .frame(width: 40, height: 44)
                .contentShape(Rectangle())
        }
        .accessibilityLabel("Menu")
    }

    private func go(_ next: Screen) {
        withAnimation(.snappy(duration: 0.4)) { screen = next }
    }
}

/// Hides the story while the app is not in use.
struct Cover: View {
    var body: some View {
        TypingDots(size: 15)
            .frame(width: 112, height: 72)
            .background(Bubble(side: .leading, radius: 34, tail: 16).fill(Palette.lime))
            .environment(\.cardTime, .infinity)
            .foregroundStyle(Palette.ink)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Palette.cobalt)
            .ignoresSafeArea()
            .accessibilityHidden(true)
    }
}
