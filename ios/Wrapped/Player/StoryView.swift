import SwiftUI

/// Plays the story. Tap for the next card, tap on the left for the one before, swipe, or hold to stop everything.
struct StoryView<Menu: View>: View {
    let deck: Deck
    /// "2026", or "Example".
    let tag: String
    /// Something lies over the story, such as a question. It waits.
    let isCovered: Bool
    @ViewBuilder let menu: () -> Menu

    @State private var player: StoryPlayer
    @State private var touch = TouchGate()
    @State private var pressTimer: Task<Void, Never>?
    @State private var dragged: CGFloat = 0
    @State private var bumps = 0
    /// Turns false when the finger leaves, and also when the system takes the touch away.
    @GestureState private var isTouching = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver
    @Environment(\.scenePhase) private var scenePhase

    init(_ deck: Deck, tag: String, startAt card: CardID? = nil, isCovered: Bool = false, @ViewBuilder menu: @escaping () -> Menu) {
        self.deck = deck
        self.tag = tag
        self.isCovered = isCovered
        self.menu = menu
        _player = State(initialValue: StoryPlayer(deck.cards.map(\.look), at: card.flatMap(deck.index) ?? 0, isStill: Launch.isStill))
    }

    var body: some View {
        GeometryReader { screen in
            let stage = Stage(screen: screen.size, safe: screen.safeAreaInsets)
            let look = deck.cards[player.index].look
            ZStack {
                look.paper.mix(with: look.ink, by: stage.fillsScreen ? 0 : 0.16)
                    .animation(.easeOut(duration: 0.3), value: player.index)
                cards(stage)
                    .overlay(alignment: .top) {
                        StoryHeader(player: player, tag: tag, ink: look.ink, top: stage.space.top - Stage.header,
                                    control: voiceOver ? .steps : player.isStill ? .none : .pause, menu: menu)
                    }
                    .clipShape(RoundedRectangle(cornerRadius: stage.corner, style: .continuous))
                    .offset(stage.offset)
            }
            .ignoresSafeArea()
            .accessibilityElement(children: .contain)
        }
        .environment(player)
        .environment(touch)
        .statusBarHidden()
        .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.7), trigger: player.index)
        .sensoryFeedback(.impact(flexibility: .rigid, intensity: 0.5), trigger: bumps)
        .onChange(of: isTouching) { if !isTouching { endTouch() } }
        .onChange(of: reduceMotion, initial: true) { player.isStill = reduceMotion || Launch.isStill }
        .onChange(of: voiceOver, initial: true) { player.hold(.voiceOver, voiceOver) }
        .onChange(of: player.index) { if voiceOver { speakNewCard() } }
        .onChange(of: scenePhase) { player.hold(.background, scenePhase != .active) }
        .onChange(of: isCovered) { player.hold(.sheet, isCovered) }
        // The story plays without a touch, and the phone must not lock in the middle of it
        .preference(key: KeepsAwake.self, value: player.bar.isRunning)
    }

    private func cards(_ stage: Stage) -> some View {
        ZStack {
            ForEach(player.layers) { layer in
                LayerView(player: player, layer: layer, card: deck.cards[layer.index], space: stage.space)
                    .offset(x: layer.id == player.layers.last?.id ? dragged : 0)
            }
        }
        .frame(width: stage.space.size.width, height: stage.space.size.height)
        .contentShape(Rectangle())
        .gesture(tap(stage.space.size.width))
        .simultaneousGesture(press(stage.space.size.width))
    }

    // MARK: Touch

    private func tap(_ width: CGFloat) -> some Gesture {
        SpatialTapGesture().onEnded { value in
            // A tap that was meant for the card before, which moved on by itself a moment ago, must not skip this one
            guard !touch.isSpent, Date.now.timeIntervalSince(player.movedByItself) > 0.18 else { return }
            step(value.location.x < width / 3 && !player.isFirst ? -1 : 1)
        }
    }

    private func press(_ width: CGFloat) -> some Gesture {
        DragGesture(minimumDistance: 0)
            .updating($isTouching) { _, isTouching, _ in isTouching = true }
            .onChanged { value in
                if pressTimer == nil { startTouch() }
                let (x, y) = (value.translation.width, value.translation.height)
                if !player.holds.contains(.drag), !player.holds.contains(.press), abs(x) > 10, abs(x) > abs(y) {
                    pressTimer?.cancel()
                    touch.isSpent = true
                    player.hold(.drag, true)
                }
                if player.holds.contains(.drag) { dragged = x * (player.canMove(x < 0 ? 1 : -1) ? 0.6 : 0.15) }
            }
            .onEnded { value in
                guard player.holds.contains(.drag) else { return }
                let x = value.translation.width
                if abs(x) > (abs(value.velocity.width) > 500 ? 18 : width * 0.18) { step(x < 0 ? 1 : -1) }
            }
    }

    /// VoiceOver stays where it was when a card slides away. This takes it to the new one, once that is in its place.
    private func speakNewCard() {
        Task {
            try? await Task.sleep(for: .milliseconds(450))
            AccessibilityNotification.ScreenChanged().post()
        }
    }

    private func step(_ step: Int) {
        if !player.move(step) { bumps += 1 }
    }

    private func startTouch() {
        touch.isSpent = false
        pressTimer = Task {
            try? await Task.sleep(for: .milliseconds(300))
            guard !Task.isCancelled else { return }
            touch.isSpent = true
            player.hold(.press, true)
        }
    }

    private func endTouch() {
        pressTimer?.cancel()
        pressTimer = nil
        player.hold(.press, false)
        player.hold(.drag, false)
        withAnimation(.snappy(duration: 0.25)) { dragged = 0 }
        // Voice Control and keyboards press a button without touching: it must not find the last touch spent. The button under
        // this finger still has to, so it asks first.
        Task {
            try? await Task.sleep(for: .milliseconds(50))
            if pressTimer == nil { touch.isSpent = false }
        }
    }
}

/// One card on the stage, sliding in or out.
private struct LayerView: View {
    let player: StoryPlayer
    let layer: StoryPlayer.Layer
    let card: Deck.Card
    let space: CardSpace
    @State private var arrived = false

    var body: some View {
        let isTop = layer.id == player.layers.last?.id
        let side = CGFloat(player.direction) * space.size.width
        TimelineView(.animation(paused: layer.frozen != nil || !player.card.isRunning)) { now in
            card.view.environment(\.cardTime, player.time(of: layer, at: now.date))
        }
        .environment(\.space, space)
        .frame(width: space.size.width, height: space.size.height)
        .background(card.look.paper)
        .foregroundStyle(card.look.ink)
        .clipShape(RoundedRectangle(cornerRadius: isTop && arrived ? 0 : space.size.width * 0.16, style: .continuous))
        .scaleEffect(isTop ? (arrived ? 1 : 0.88) : 0.9)
        .offset(x: isTop ? (arrived ? 0 : side) : -side * 0.22)
        .animation(player.isStill ? nil : Self.slide, value: isTop)
        .zIndex(Double(layer.id))
        .allowsHitTesting(isTop)
        .accessibilityElement(children: card.look.isInteractive ? .contain : .ignore)
        .accessibilityLabel(card.label)
        .accessibilityIdentifier("card-\(card.id.rawValue)")
        .accessibilityHidden(!isTop)
        // Before the buttons above it
        .accessibilitySortPriority(1)
        .accessibilityScrollAction { player.move($0 == .trailing || $0 == .bottom ? 1 : -1) }
        .onAppear {
            guard !player.isStill, player.layers.count > 1 else {
                arrived = true
                player.settled(layer.id)
                return
            }
            withAnimation(Self.slide) { arrived = true } completion: { player.settled(layer.id) }
        }
    }

    private static let slide = Animation.timingCurve(0.22, 0.88, 0.26, 1, duration: 0.34)
}
