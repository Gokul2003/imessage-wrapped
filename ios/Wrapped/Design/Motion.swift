import SwiftUI

extension EnvironmentValues {
    /// Seconds since the card appeared, without the time it was held. Everything that moves on a card is worked out from
    /// this one number. So holding a card freezes it in the middle of a move, coming back to it starts it again, and any
    /// moment of it can be drawn as a picture. Infinite: everything is in its final place, as with Reduce Motion.
    @Entry var cardTime = Double.infinity
}

/// How something gets from 0 to 1.
enum Motion: Sendable {
    /// Fast at first, then a long, soft stop. For most things.
    case settle(Double)
    /// Overshoots a little, like something that was thrown and lands. For bubbles and pictures.
    case land
    case even(Double)

    func callAsFunction(_ time: Double, after delay: Double = 0) -> Double {
        let t = time - delay
        if t <= 0 { return 0 }
        guard t.isFinite else { return 1 }
        switch self {
        case .settle(let seconds): return Self.curve.value(at: min(1, t / seconds))
        case .land: return t > 3 ? 1 : Self.spring.value(target: 1.0, initialVelocity: 0, time: t)
        case .even(let seconds): return min(1, t / seconds)
        }
    }

    private static let curve = UnitCurve.bezier(startControlPoint: UnitPoint(x: 0.16, y: 1), endControlPoint: UnitPoint(x: 0.3, y: 1))
    private static let spring = Spring(response: 0.42, dampingRatio: 0.62)
}

/// Where a piece of a card comes from. It moves to its own place once, when its card appears.
struct Pose {
    var opacity = 1.0
    var width: CGFloat = 1
    var height: CGFloat = 1
    var x: CGFloat = 0
    var y: CGFloat = 0
    var turn = 0.0
    var anchor = UnitPoint.center

    static func small(from anchor: UnitPoint = .center) -> Pose { Pose(width: 0, height: 0, anchor: anchor) }
}

private struct Entrance: ViewModifier {
    let from: Pose
    let delay: Double
    let motion: Motion
    @Environment(\.cardTime) private var time

    func body(content: Content) -> some View {
        let there = motion(time, after: delay), away = 1 - there
        // A size of exactly nothing cannot be drawn, and is not worth drawing
        content
            .scaleEffect(x: max(0.001, there + from.width * away), y: max(0.001, there + from.height * away), anchor: from.anchor)
            .rotationEffect(.degrees(from.turn * away), anchor: from.anchor)
            .offset(x: from.x * away, y: from.y * away)
            .opacity(there <= 0 && from.width * from.height == 0 ? 0 : min(1, there + from.opacity * away))
    }
}

extension View {
    func enters(from pose: Pose, after delay: Double = 0, _ motion: Motion = .settle(0.6)) -> some View {
        modifier(Entrance(from: pose, delay: delay, motion: motion))
    }

    /// Comes up from below while it fades in. The pieces of a card use steps 0, 1, 2...: one step is 0.14 seconds.
    func rises(_ step: Double = 0) -> some View {
        enters(from: Pose(opacity: 0, y: 26), after: step * 0.14)
    }

    /// Grows out of `anchor`. For a bubble that is the corner with its tail.
    func pops(after delay: Double = 0, from anchor: UnitPoint = .center) -> some View {
        enters(from: .small(from: anchor), after: delay, .land)
    }
}

private struct Nudge: ViewModifier {
    let delay: Double
    @Environment(\.cardTime) private var time

    func body(content: Content) -> some View {
        // Twice in a row, then a pause
        let beat = time.isFinite && time > delay ? (time - delay).truncatingRemainder(dividingBy: 2.6) : 0
        content.scaleEffect(beat > 0 && beat < 0.9 ? 1 + 0.05 * abs(sin(beat / 0.45 * .pi)) : 1)
    }
}

extension View {
    /// Grows a little now and then: this is what to tap.
    func nudges(after delay: Double = 0) -> some View { modifier(Nudge(delay: delay)) }
}

/// Hands its content a number that goes from 0 to 1, for what `enters` cannot do: a bar that grows, a line that is drawn.
/// With `.land` it goes a little past 1 on the way.
struct Reveal<Content: View>: View {
    var after = 0.0
    var motion = Motion.settle(0.9)
    @ViewBuilder let content: (CGFloat) -> Content
    @Environment(\.cardTime) private var time

    var body: some View { content(motion(time, after: after)) }
}

/// Hands its content a number that swings between -1 and 1, starting at 0, for as long as the card shows.
struct Sway<Content: View>: View {
    let seconds: Double
    var after = 0.0
    @ViewBuilder let content: (CGFloat) -> Content
    @Environment(\.cardTime) private var time

    var body: some View {
        let t = time - after
        content(t > 0 && t.isFinite ? sin(2 * .pi * t / seconds) : 0)
    }
}

/// A number that runs up to its value. It keeps the place of the final number, so nothing around it moves.
struct CountUp: View {
    let value: Int
    let size: CGFloat
    var after = 0.0
    var alignment = HorizontalAlignment.leading
    @Environment(\.cardTime) private var time

    var body: some View {
        let now = Double(value) * min(1, Motion.settle(1.1)(time, after: after))
        let width = Display.ink([Say.int(value)], size: size, digits: true).width
        let anchor: UnitPoint = alignment == .trailing ? .trailing : alignment == .center ? .center : .leading
        Poster(Say.int(value), size: size, digits: true)
            .hidden()
            .overlay(alignment: Alignment(horizontal: alignment, vertical: .lastTextBaseline)) {
                Poster(Say.int(Int(now.rounded())), size: size, digits: true)
                    // 40 is wider than 41. On the way it is squeezed a little, or it would run into what stands beside it
                    .visualEffect { number, box in number.scaleEffect(x: min(1, width / box.size.width), anchor: anchor) }
            }
            .accessibilityElement()
            .accessibilityLabel(Say.int(value))
    }
}
