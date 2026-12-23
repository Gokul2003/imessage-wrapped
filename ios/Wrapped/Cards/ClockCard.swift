import SwiftUI

/// Every message by the hour, on a dial with 24 hours. The hand goes around once and stops at the busiest one, which stands
/// below in large type. The hours after midnight have the colour of the bar at the bottom, which adds them up.
struct ClockCard: StoryCard {
    static let look = CardLook(paper: Palette.violet, ink: Palette.cream, seconds: 8)
    let label: String

    private let hours: [Int]
    private let peak: Int
    private let scope: String
    /// "9%", or nil when next to nothing came in the middle of the night.
    private let night: String?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let hours = story.clock?.hours, hours.count == 24, let most = hours.max(), most > 0 else { return nil }
        self.hours = hours
        let stated = story.clock?.peakHour ?? 0
        peak = hours.indices.contains(stated) && hours[stated] == most ? stated : hours.firstIndex(of: most)!
        scope = "Every message\(story.groupsIncluded)"
        let share = story.clock?.lateNightShare ?? Double(hours[..<4].reduce(0, +)) / Double(hours.reduce(0, +))
        night = share >= 0.005 ? "\(max(1, Int((share * 100).rounded(.toNearestOrEven))))%" : nil
        var label = "\(scope), hour by hour. You are busiest at \(Say.hourText(peak)): \(Say.count(most, "message")) between \(Say.hourText(peak)) and \(Say.hourText(peak + 1))."
        if let night { label += " \(night) landed between midnight and 4 AM." }
        self.label = label
    }

    private var isTall: Bool { space.isTall }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        let bar = night == nil ? 0 : u * 16 + space.bottom
        VStack(alignment: .leading, spacing: 0) {
            Poster("Hour by hour", size: Display.size("Hour by hour", room: room, most: u * (isTall ? 20 : 12)))
                .rises(0)
            Text(scope)
                .words(.bold)
                .padding(.top, u * 2)
                .rises(1)
            Spacer(minLength: u * 4)
            dial(room)
                .layoutPriority(1)
            Spacer(minLength: u * 4)
            busiest(room)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, night == nil ? space.bottom + u * 4 : bar + u * 5)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .overlay(alignment: .bottom) { late.frame(height: bar) }
    }

    // MARK: The dial

    private func dial(_ room: CGFloat) -> some View {
        // Four hours have their name around the rim. That takes the height of a capital, and a gap
        let capital = space.text * 0.71, edge = capital + space.u * 1.4
        return GeometryReader { box in
            let side = min(box.size.width, box.size.height) - 2 * edge, out = side / 2 + edge - capital / 2
            ZStack {
                Dial(hours: hours, peak: peak).frame(width: side, height: side)
                Text("12 AM").offset(y: -out)
                Text("6 AM").rotationEffect(.degrees(90)).offset(x: out)
                Text("Noon").offset(y: out)
                Text("6 PM").rotationEffect(.degrees(-90)).offset(x: -out)
            }
            .words(.bold)
            .frame(width: box.size.width, height: box.size.height)
        }
        .frame(maxHeight: room)
        .enters(from: Pose(opacity: 0, width: 0.86, height: 0.86), after: 0.1)
    }

    // MARK: The busiest hour

    private func busiest(_ room: CGFloat) -> some View {
        let hour = Say.hourText(peak), count = Say.count(hours[peak], "message")
        let size = Display.size(hour, room: room, most: space.unit * (isTall ? 40 : 28))
        return VStack(alignment: .leading, spacing: space.unit * 3.4) {
            // It comes up behind an edge instead of fading in: half lime and half violet is grey
            Poster(hour, size: size)
                .foregroundStyle(Palette.lime)
                .enters(from: Pose(y: size * 0.85), after: 1.3, .settle(0.7))
                .mask { Rectangle().padding(-2) }
            Text(isTall ? "is your peak hour.\n\(count), \(hour) to \(Say.hourText(peak + 1))." : "is your peak hour. \(count).")
                .words(.bold)
                .rises(10.5)
        }
    }

    // MARK: The night

    @ViewBuilder private var late: some View {
        if let night {
            let u = space.unit, moon = u * 11, gap = u * 3.4, words = ["landed between", "midnight and 4 AM."]
            let taken = moon + 2 * gap + (words.map { Display.width($0, size: space.text, weight: .bold, tracking: 0) }.max() ?? 0)
            HStack(spacing: gap) {
                Drawing("M26 3A18 18 0 1 0 37 27 15 15 0 0 1 26 3Z", box: CGRect(x: 0, y: 0, width: 40, height: 40))
                    .frame(width: moon, height: moon)
                Poster(night, size: Display.size(night, room: space.size.width - 2 * space.margin - taken, most: u * 13))
                Text(words.joined(separator: "\n")).words(.bold).fixedSize()
            }
            .padding(.horizontal, space.margin)
            .padding(.bottom, space.bottom * 0.7)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
            .foregroundStyle(Palette.ink)
            .background(Palette.pink)
            .enters(from: Pose(y: u * 16 + space.bottom), after: 1.55, .settle(0.6))
        }
    }
}

/// Midnight is at the top. The further an hour reaches out, the more messages it had.
private struct Dial: View {
    let hours: [Int]
    let peak: Int
    @Environment(\.cardTime) private var time

    /// The hand leaves the busiest hour, goes around once and slows down on its way back there.
    private static let sweep = UnitCurve.bezier(startControlPoint: UnitPoint(x: 0.35, y: 0.2), endControlPoint: UnitPoint(x: 0.6, y: 1))
    private static let start = 0.25, seconds = 1.3
    /// Bounces so little that a full hour does not touch the words around the rim.
    private static let growth = Spring(response: 0.42, dampingRatio: 0.75)
    private static let empty = Slices(reach: Array(repeating: 1, count: 24))
    private static let hand = Drawing("M96 100 98.6 70A1.6 1.6 0 0 1 101.4 70L104 100ZM94 100a6 6 0 1 1 12 0a6 6 0 1 1-12 0Z", box: CGRect(x: 0, y: 0, width: 200, height: 200))

    var body: some View {
        let turn = Self.sweep.value(at: Motion.even(Self.seconds)(time, after: Self.start))
        ZStack {
            Self.empty.fill(Color(hex: 0x5A1CE6))
            slices(4..<24).fill(Palette.cream)
            slices(0..<4).fill(Palette.pink)
            slices(peak..<peak + 1).fill(Palette.lime)
            Circle().fill(Palette.ink).scaleEffect(0.336)
            Sway(seconds: 5, after: 2) { sway in
                Self.hand.fill(Palette.lime).rotationEffect(.degrees((Double(peak) + 0.5) * 15 - 360 * (1 - turn) + 4 * sway))
            }
        }
    }

    /// These hours, as far as they have grown by now. An hour starts when the hand gets to it.
    private func slices(_ part: Range<Int>) -> Slices {
        Slices(reach: hours.indices.map { hour in
            guard hours[hour] > 0, part.contains(hour), hour != peak || part.count == 1 else { return 0 }
            let way = (Double((hour - peak + 23) % 24) + 0.5) / 24
            let since = time - Self.start - Self.seconds * Self.sweep.inverse.value(at: way)
            // An hour with a handful of messages is still more than a scratch
            return max(0.02, Double(hours[hour]) / Double(hours[peak])) * Self.growth.value(target: 1, initialVelocity: 0, time: min(3, max(0, since)))
        })
    }
}

private struct Slices: Shape, Equatable {
    /// For every hour, from the face (0) to the rim (1).
    let reach: [Double]

    func path(in rect: CGRect) -> Path {
        let middle = CGPoint(x: rect.midX, y: rect.midY), rim = rect.width / 2, face = rim * 0.36, gap = rim * 0.012
        var path = Path()
        for (hour, reach) in reach.enumerated() where reach > 0 {
            let from = Double(hour) * .pi / 12 - .pi / 2, to = from + .pi / 12, end = face + (rim - face) * reach
            // The gap between two hours is as wide at the rim as it is at the face
            let near = asin(gap / face), far = asin(gap / end)
            path.move(to: CGPoint(x: middle.x + face * cos(from + near), y: middle.y + face * sin(from + near)))
            path.addArc(center: middle, radius: face, startAngle: .radians(from + near), endAngle: .radians(to - near), clockwise: false)
            path.addArc(center: middle, radius: end, startAngle: .radians(to - far), endAngle: .radians(from + far), clockwise: true)
            path.closeSubpath()
        }
        return path
    }
}
