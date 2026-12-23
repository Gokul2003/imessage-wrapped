import SwiftUI

/// What the app shows as long as there is no story on this phone.
struct WelcomeView: View {
    let start: () -> Void
    let example: () -> Void

    var body: some View {
        Screen(paper: Palette.cobalt, ink: Palette.cream) { Title(start: start, example: example) }
    }

    private struct Title: View {
        let start: () -> Void
        let example: () -> Void
        @Environment(\.space) private var space
        @ScaledMetric(relativeTo: .headline) private var linkSize = 17

        var body: some View {
            let u = space.unit
            // The first bubble, with the space inside it, is as wide as the screen allows
            let size = (space.size.width - 2 * space.margin) / (Display.width("Your year", size: 100) / 100 + 0.84)
            TopAndBottom(hasHeader: false) {
                Spacer(minLength: 0)
                VStack(alignment: .leading, spacing: u * 3) {
                    bubble("Your year", size, Palette.cream, .leading).pops(after: 0.15, from: .bottomLeading)
                    bubble("in texts", size, Palette.lime, .trailing).pops(after: 0.55, from: .bottomTrailing)
                    TypingDots(size: size * 0.24)
                        .frame(width: size * 1.75, height: size * 1.15)
                        .background(Bubble(side: .leading, radius: size * 0.55, tail: size * 0.26).fill(Palette.coral))
                        .pops(after: 1.05, from: .bottomLeading)
                }
            } bottom: {
                VStack(alignment: .leading, spacing: 16) {
                    Text("Your Mac counts your messages. Your iPhone plays the story. Nothing goes to a server.")
                        .words(.semibold)
                    BigButton(title: "Get my Wrapped", paper: Palette.lime, ink: Palette.ink, action: start)
                        .accessibilityIdentifier("start")
                    Button(action: example) {
                        Text("See an example first")
                            .font(.system(size: linkSize, weight: .bold))
                            .wrapsInTheMiddle()
                            .frame(maxWidth: .infinity, minHeight: 44)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("example")
                }
                .rises(9)
            }
        }

        private func bubble(_ text: String, _ size: CGFloat, _ paper: Color, _ side: Bubble.Side) -> some View {
            Poster(text, size: size)
                .padding(.horizontal, size * 0.42)
                .padding(.top, size * 0.44)
                .padding(.bottom, size * 0.44)
                .foregroundStyle(Palette.ink)
                .background(Bubble(side: side, radius: size * 0.62, tail: size * 0.26).fill(paper))
                .frame(maxWidth: .infinity, alignment: side == .leading ? .leading : .trailing)
        }
    }
}
