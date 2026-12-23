import SwiftUI

/// A screen outside the story, in the same style: it has a `\.space` and a `\.cardTime` like a card.
struct Screen<Content: View>: View {
    let paper: Color
    let ink: Color
    @ViewBuilder let content: () -> Content
    @State private var start = Date.now
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let isStill = reduceMotion || Launch.isStill
        GeometryReader { screen in
            let stage = Stage(screen: screen.size, safe: screen.safeAreaInsets)
            TimelineView(.animation(paused: isStill)) { now in
                content()
                    .environment(\.cardTime, isStill ? .infinity : now.date.timeIntervalSince(start))
            }
            .environment(\.space, stage.space)
            .environment(\.followsTextSize, true)
            .frame(width: stage.space.size.width, height: stage.space.size.height)
            .offset(stage.offset)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .foregroundStyle(ink)
            .background(paper)
            .ignoresSafeArea()
        }
    }
}

/// Something at the top and something at the bottom, with the rest of the screen between them. With a large text size it may
/// not fit: then it scrolls.
struct TopAndBottom<Top: View, Bottom: View>: View {
    /// Room for the button that goes back.
    var hasHeader = true
    @ViewBuilder let top: () -> Top
    @ViewBuilder let bottom: () -> Bottom
    @Environment(\.space) private var space

    var body: some View {
        ViewThatFits(in: .vertical) {
            stack
            ScrollView { stack }.scrollIndicators(.hidden)
        }
    }

    private var stack: some View {
        VStack(alignment: .leading, spacing: 0) {
            top()
            Spacer(minLength: space.unit * 4)
            bottom()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + space.unit * 4 - (hasHeader ? 0 : Stage.header))
        .padding(.bottom, max(space.bottom, 16))
    }
}

/// One step on the way to the story: something big at the top, something to do or to know at the bottom.
struct Step<Top: View, Bottom: View>: View {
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

/// The big round-ended button of the app.
struct BigButton: View {
    let title: String
    var paper = Palette.ink
    var ink = Palette.cream
    let action: () -> Void
    @ScaledMetric(relativeTo: .headline) private var size = 19

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: size, weight: .heavy))
                .wrapsInTheMiddle()
                .padding(.horizontal, 20)
                .padding(.vertical, 12)
                .frame(maxWidth: .infinity, minHeight: 58)
                .background(paper, in: RoundedRectangle(cornerRadius: 29))
                .foregroundStyle(ink)
        }
        .buttonStyle(Pressed())
    }

    struct Pressed: ButtonStyle {
        func makeBody(configuration: Configuration) -> some View {
            configuration.label
                .scaleEffect(configuration.isPressed ? 0.96 : 1)
                .animation(.snappy(duration: 0.18), value: configuration.isPressed)
        }
    }
}

/// A second choice below it.
struct SmallButton: View {
    let title: String
    let action: () -> Void
    @ScaledMetric(relativeTo: .headline) private var size = 17

    init(_ title: String, action: @escaping () -> Void) {
        (self.title, self.action) = (title, action)
    }

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.system(size: size, weight: .bold))
                .wrapsInTheMiddle()
                .frame(maxWidth: .infinity, minHeight: 44)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

extension Text {
    /// The words of a button. With a large text size they take more than one line instead of ending in "...".
    func wrapsInTheMiddle() -> some View { multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true) }
}

/// Whether the screen has to stay on although nobody touches it. One view that needs it is enough.
struct KeepsAwake: PreferenceKey {
    static let defaultValue = false
    static func reduce(value: inout Bool, nextValue: () -> Bool) { value = nextValue() || value }
}
