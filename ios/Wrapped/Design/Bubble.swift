import SwiftUI

/// The motif of the story: a chat bubble. The tail hangs outside the frame, so the frame is the body of the bubble.
struct Bubble: Shape {
    enum Side: Sendable { case leading, trailing }
    enum Tail: Sendable {
        /// The bottom corner runs out into a point: big and calm, for blocks of colour.
        case sweep
        /// A hook below the corner, as in Messages: for bubbles that hold words.
        case hook
    }

    var side: Side
    var radius: CGFloat
    /// Width and height of the tail. 0: none, and the corner is square.
    var tail: CGFloat
    var style: Tail = .sweep

    var animatableData: AnimatablePair<CGFloat, CGFloat> {
        get { AnimatablePair(radius, tail) }
        set { (radius, tail) = (newValue.first, newValue.second) }
    }

    func path(in rect: CGRect) -> Path {
        let path = trailing(in: CGRect(origin: .zero, size: rect.size))
        guard side == .leading else { return path.offsetBy(dx: rect.minX, dy: rect.minY) }
        let mirror = CGAffineTransform(scaleX: -1, y: 1).concatenating(.init(translationX: rect.maxX, y: rect.minY))
        return path.applying(mirror)
    }

    private func trailing(in r: CGRect) -> Path {
        let radius = min(radius, r.width / 2, r.height / 2), t = min(tail, r.height)
        var p = Path()
        p.move(to: CGPoint(x: radius, y: 0))
        p.addLine(to: CGPoint(x: r.maxX - radius, y: 0))
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: 0), tangent2End: CGPoint(x: r.maxX, y: radius), radius: radius)
        switch style {
        case .sweep:
            p.addLine(to: CGPoint(x: r.maxX, y: r.maxY - t))
            p.addArc(center: CGPoint(x: r.maxX + t, y: r.maxY - t), radius: t, startAngle: .degrees(180), endAngle: .degrees(90), clockwise: true)
        case .hook:
            // Drawn in a square of side t that reaches 42% of its width past the bubble
            func at(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: r.maxX + (x - 0.58) * t, y: r.maxY + (y - 1) * t) }
            p.addLine(to: at(0.58, 0))
            p.addQuadCurve(to: at(1, 1), control: at(0.58, 0.74))
            p.addQuadCurve(to: at(0.45, 0.87), control: at(0.62, 1))
            p.addQuadCurve(to: at(0.1, 1), control: at(0.34, 1))
        }
        p.addLine(to: CGPoint(x: radius, y: r.maxY))
        p.addArc(tangent1End: CGPoint(x: 0, y: r.maxY), tangent2End: CGPoint(x: 0, y: r.maxY - radius), radius: radius)
        p.addLine(to: CGPoint(x: 0, y: radius))
        p.addArc(tangent1End: .zero, tangent2End: CGPoint(x: radius, y: 0), radius: radius)
        p.closeSubpath()
        return p
    }
}

/// Three dots: somebody is typing.
struct TypingDots: View {
    var size: CGFloat
    var colour = Palette.ink
    @Environment(\.cardTime) private var time

    var body: some View {
        HStack(spacing: size * 0.55) {
            ForEach(0..<3, id: \.self) { i in
                let wave = time.isFinite ? max(0, sin(2 * .pi * (time / 1.2 - Double(i) * 0.14))) : 0
                Circle()
                    .fill(colour)
                    .frame(width: size, height: size)
                    .offset(y: -size * 0.45 * wave)
                    .opacity(1 - 0.5 * wave)
            }
        }
        .accessibilityHidden(true)
    }
}
