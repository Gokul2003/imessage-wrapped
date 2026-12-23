import SwiftUI

/// Above every card: one bar per card, the year, pause, and the menu.
struct StoryHeader<Menu: View>: View {
    let player: StoryPlayer
    let tag: String
    let ink: Color
    /// Room for the status bar.
    let top: CGFloat
    var control = Control.pause
    @ViewBuilder let menu: () -> Menu

    /// Beside the menu. Nothing moves with Reduce Motion, so there is nothing to pause. With VoiceOver the story waits for these
    /// two buttons.
    enum Control { case pause, steps, none }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 3) {
                ForEach(0..<player.count, id: \.self) { ProgressBar(player: player, index: $0) }
            }
            .frame(height: 4)
            .accessibilityHidden(true)
            HStack(spacing: 6) {
                Bubble(side: .leading, radius: 4.5, tail: 6, style: .hook)
                    .frame(width: 16, height: 12.5)
                    .padding(.leading, 4)
                    .accessibilityHidden(true)
                Text(tag)
                    .font(.system(size: 14, weight: .heavy))
                Spacer()
                switch control {
                case .pause:
                    HeaderButton(player.isPaused ? "Play" : "Pause", icon: player.isPaused ? "play.fill" : "pause.fill") { player.hold(.button, !player.isPaused) }
                case .steps:
                    HeaderButton("Previous card", icon: "chevron.left") { player.move(-1) }.disabled(player.isFirst)
                    HeaderButton("Next card", icon: "chevron.right") { player.move(1) }.disabled(player.isLast)
                case .none:
                    EmptyView()
                }
                menu()
            }
            .frame(height: 44)
            .dynamicTypeSize(.large)
        }
        .padding(.horizontal, 12)
        .padding(.top, top)
        .foregroundStyle(ink)
        .animation(.easeOut(duration: 0.2), value: player.index)
        // Nothing but the card while a finger holds it
        .opacity(player.holds.contains(.press) ? 0 : 1)
        .animation(.easeOut(duration: 0.18), value: player.holds.contains(.press))
    }
}

struct HeaderButton: View {
    let title: String
    let icon: String
    let action: () -> Void

    init(_ title: String, icon: String, action: @escaping () -> Void) {
        (self.title, self.icon, self.action) = (title, icon, action)
    }

    var body: some View {
        Button(action: action) {
            Image(systemName: icon)
                .font(.system(size: 16, weight: .bold))
                .frame(width: 40, height: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
    }
}

/// Only the bar of the current card is drawn again while time runs.
private struct ProgressBar: View {
    let player: StoryPlayer
    let index: Int

    var body: some View {
        Capsule().opacity(0.28).overlay {
            if index < player.index { Capsule() }
            if index == player.index {
                TimelineView(.animation(paused: !player.bar.isRunning)) { now in
                    GeometryReader { box in
                        Capsule().offset(x: -box.size.width * (1 - player.fill(at: now.date)))
                    }
                }
            }
        }
        .clipShape(Capsule())
    }
}
