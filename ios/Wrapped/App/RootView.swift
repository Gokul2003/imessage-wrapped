import SwiftUI

/// Which screen shows. With a story on the phone the app opens straight into it.
struct RootView: View {
    @State private var library: Library
    @State private var screen: Screen
    @State private var asksToDelete = false
    @Environment(\.scenePhase) private var scenePhase

    enum Screen: Hashable { case welcome, connect, example, story }

    init() {
        let library = Library()
        _library = State(initialValue: library)
        let first: Screen = switch Launch.screen {
        case .welcome: .welcome
        case .example: .example
        case .connect: .connect
        case nil: library.deck == nil ? .welcome : .story
        }
        _screen = State(initialValue: first)
    }

    var body: some View {
        ZStack {
            switch screen {
            case .welcome:
                WelcomeView { go(.connect) } example: { go(.example) }.transition(.opacity)
            case .connect:
                ConnectView(save: library.save) { go(library.deck == nil ? .welcome : .story) } done: { go(.story) }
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
                    StoryView(deck, tag: deck.story.periodLabel ?? "Wrapped", startAt: Launch.card, isCovered: asksToDelete) { menu }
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
            guard scenePhase == .active, screen == .welcome, Launch.screen == nil else { return }
            library.reload()
            if library.deck != nil { screen = .story }
        }
        .confirmationDialog("Delete your Wrapped from this iPhone?", isPresented: $asksToDelete, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                go(.welcome)
                library.delete()
            }
        } message: {
            Text("Your messages stay as they are. You can get it again from your Mac.")
        }
    }

    private var menu: some View {
        Menu {
            Button("Get new numbers", systemImage: "arrow.clockwise") { go(.connect) }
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
private struct Cover: View {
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
