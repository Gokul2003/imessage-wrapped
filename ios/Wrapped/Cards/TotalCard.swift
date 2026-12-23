import SwiftUI

/// Every message of the year in one number, as large as the phone allows. Below it, how much of it was one-on-one and how
/// much in groups, side by side and to scale.
struct TotalCard: StoryCard {
    static let look = CardLook(paper: Palette.lime, ink: Palette.ink, seconds: 8)
    let label: String

    private let total: Int
    /// One line per row: "24," and "733".
    private let rows: [String]
    private let when: String
    private let pace: Int?
    private let direct: Int, grouped: Int
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let total = story.total, total > 0 else { return nil }
        self.total = total
        var rows = Say.int(total).split(separator: ",").map(String.init)
        // "2,083" stays on one line: a single digit is not a line of its own
        if rows.count > 1, rows[0].count == 1 { rows[0...1] = [rows[0] + "," + rows[1]] }
        self.rows = rows.indices.map { $0 < rows.count - 1 ? rows[$0] + "," : rows[$0] }
        when = ["", "of all time"].contains(story.when) ? "in all" : story.when
        let average = story.averagePerDay ?? story.daysInRange.map { Double(total) / Double(max(1, $0)) } ?? 0
        // Halves go to the even number, as on the page of the Mac
        pace = average >= 1.5 ? Int(average.rounded(.toNearestOrEven)) : nil
        direct = story.direct?.total ?? 0
        grouped = story.groups?.total ?? 0
        var label = "\(Say.count(total, "message")), sent and received, \(when)"
        if direct > 0, grouped > 0 { label += ". \(Say.int(direct)) one-on-one and \(Say.int(grouped)) in group chats" }
        else if direct > 0 { label += ". All of them one-on-one" }
        else if grouped > 0 { label += ". All of them in groups" }
        self.label = label
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        let bar = u * (space.isTall ? 41 : 32)
        VStack(alignment: .leading, spacing: 0) {
            Text(when.prefix(1).uppercased() + when.dropFirst() + ",\nyou sent and received")
                .words(.bold)
                .rises(0)
            Odometer(rows: rows, colour: Palette.cobalt)
                .frame(maxHeight: Odometer.tallest(rows, room: room))
                .padding(.top, u * 5)
                .padding(.bottom, u * 5)
            Poster(Say.plural(total, "message"), size: Display.size("messages", room: room, most: u * 23))
                .rises(6)
            if let pace {
                Text("That’s \(Say.int(pace)) a day.")
                    .words(.bold, 1.1)
                    .padding(.top, u * 3)
                    .rises(7)
            }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, bar + u * 5)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .overlay(alignment: .bottom) { mix.frame(height: bar) }
    }

    // MARK: One-on-one and groups

    @ViewBuilder private var mix: some View {
        if direct > 0, grouped > 0 {
            let whole = space.size.width, share = CGFloat(direct) / CGFloat(direct + grouped)
            // Both parts keep the room for their number and their word, however small they are
            let least = space.margin + Display.width("one-on-one", size: space.text, weight: .bold, tracking: 0) + space.u * 3
            let left = min(whole - space.u * 27, max(least, whole * share))
            HStack(spacing: 0) {
                part(direct, "one-on-one", width: left, paper: Palette.ink, ink: Palette.lime, delay: 1.5)
                part(grouped, "groups", width: whole - left, paper: Palette.cobalt, ink: Palette.cream, delay: 1.65)
            }
        } else if direct + grouped > 0, total > 1 {
            part(nil, direct > 0 ? "one-on-one" : "in groups", width: space.size.width, paper: Palette.ink, ink: Palette.lime, delay: 1.5)
        }
    }

    private func part(_ count: Int?, _ title: String, width: CGFloat, paper: Color, ink: Color, delay: Double) -> some View {
        let edge = title == "groups" ? space.u * 3.6 : space.margin
        let number = count.map(Say.int) ?? "All of them"
        return VStack(alignment: .leading, spacing: space.u * 2) {
            Poster(number, size: Display.size(number, room: width - edge - space.u * 3, most: space.unit * 15))
            Text(Say.whole(title)).words(.bold)
        }
        .padding(.leading, edge)
        .padding(.bottom, space.bottom * 0.6)
        .frame(width: width, alignment: .leading)
        .frame(maxHeight: .infinity)
        .foregroundStyle(ink)
        .background(paper)
        .enters(from: Pose(y: space.u * 45), after: delay, .settle(0.7))
    }
}

/// The digits roll into place like those of an old counter, one column after the other. They take the height they are given.
private struct Odometer: View {
    let rows: [String]
    let colour: Color

    /// Of one digit. The longest line fills the width; a comma counts only if it stands behind that many digits.
    private static func width(_ rows: [String], room: CGFloat) -> CGFloat {
        let most = rows.map { $0.filter(\.isNumber).count }.max() ?? 1
        let long = rows.map { row in row.reduce(CGFloat(0)) { $0 + ($1 == "," ? 0.3 : 1) } }.max() ?? 1
        return room / max(CGFloat(most), long)
    }

    /// Digits can only be stretched so far. A number on one line may be stretched further than one on two.
    static func tallest(_ rows: [String], room: CGFloat) -> CGFloat {
        let width = width(rows, room: room), digits = rows.joined().filter(\.isNumber).count
        return width * ((rows.count == 1 && digits > 2 ? 3.4 : 2.05) * CGFloat(rows.count) + 0.13 * CGFloat(rows.count - 1))
    }

    var body: some View {
        GeometryReader { box in
            let width = Self.width(rows, room: box.size.width), gap = width * 0.13
            let height = (box.size.height - gap * CGFloat(rows.count - 1)) / CGFloat(rows.count)
            VStack(alignment: .leading, spacing: gap) {
                ForEach(rows.indices, id: \.self) { r in
                    let before = rows[..<r].joined().count
                    HStack(alignment: .bottom, spacing: 0) {
                        ForEach(Array(rows[r].enumerated()), id: \.offset) { c, character in
                            if let digit = character.wholeNumberValue {
                                RollingDigit(value: digit, column: before + c)
                                    .frame(width: width, height: height)
                            } else {
                                Drawing("M15 0a15 15 0 0 1 15 15c0 14-9 25-24 29 5-5 8-9 9-14A15 15 0 0 1 15 0Z", box: CGRect(x: 0, y: 0, width: 30, height: 44))
                                    .fill(colour)
                                    .frame(width: width * 0.28, height: width * 0.41)
                                    .offset(x: width * 0.02, y: width * 0.12)
                                    .pops(after: 1.25, from: .top)
                            }
                        }
                    }
                    // A 1 has a lot of empty space in front of it. Without it the number starts at the margin, like the words
                    .offset(x: -width * (rows[r].first?.wholeNumberValue.map { Outline.digits[$0].boundingRect.minX } ?? 0))
                }
            }
        }
        .accessibilityHidden(true)
    }
}

private struct RollingDigit: View {
    let value: Int
    let column: Int
    @Environment(\.cardTime) private var time

    var body: some View {
        // Only the digit that leaves and the one that comes are drawn
        let left = Double(5 + column * 2) * (1 - Motion.settle(1.2 + 0.14 * Double(column))(time, after: 0.1))
        let next = Int(left.rounded(.up)), part = CGFloat(Double(next) - left)
        GeometryReader { box in
            let step = box.size.height * 1.14
            digit(next).offset(y: part * step)
            if next > 0 { digit(next - 1).offset(y: (part - 1) * step) }
        }
        .padding(.vertical, 2)
        .mask { Rectangle().padding(.vertical, -4) }
        .padding(.vertical, -2)
    }

    private func digit(_ back: Int) -> Digit { Digit(value: ((value - back) % 10 + 10) % 10) }
}
