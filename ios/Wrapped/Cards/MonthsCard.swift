import SwiftUI

/// Who had the most one-on-one messages in each month, from January down. Months in a row with the same person are one
/// block, as high as it has months. A whole history is told by year.
struct MonthsCard: StoryCard {
    static let look = CardLook(paper: Palette.cobalt, ink: Palette.cream, seconds: 9)
    let label: String

    private let title: String
    private let sub: String
    private let reigns: [Reign]
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let periods = story.periods else { return nil }
        let items = periods.items.filter { !$0.label.isEmpty }.map { (label: $0.label, name: $0.name == "" ? nil : $0.name) }
        let leaders = items.compactMap(\.name)
        guard leaders.count > 1 else { return nil }

        let unit = periods.unit, colours = story.personColours
        var reigns: [Reign] = []
        for (i, item) in items.enumerated() {
            // The list has no entry for a month without messages
            let isNext = i == 0 || Self.follows(item.label, items[i - 1].label)
            if isNext, let last = reigns.last, last.name == item.name {
                reigns[reigns.count - 1].labels.append(item.label)
            } else {
                let name = item.name ?? ""
                reigns.append(Reign(name: item.name, labels: [item.label], unit: unit, first: i, isAfterGap: !isNext,
                                    colour: colours[name] ?? Palette.cream, photo: story.hasPhoto(name) ? Avatar(story, name) : nil))
            }
        }
        self.reigns = reigns
        title = "Who ran\neach \(unit)"
        switch Set(leaders).count {
        case 1: sub = "One-on-one, it was one person every \(unit)."
        case leaders.count: sub = "One-on-one, a new #1 every \(unit)."
        case let people: sub = "\(people) people took a turn at #1, one-on-one."
        }
        label = "Who you messaged most in each \(unit). \(sub.replacingOccurrences(of: "#", with: "number ")) "
            + reigns.compactMap(\.spoken).joined(separator: ". ")
    }

    /// Whether two labels are neighbours: "Jan" and "Feb", "2024" and "2025".
    private static func follows(_ label: String, _ before: String) -> Bool {
        func place(_ label: String) -> Int? { Int(label) ?? Say.months.firstIndex { $0.hasPrefix(label) } }
        guard let a = place(before), let b = place(label) else { return true }
        return b == a + 1
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            Poster(title, size: Display.size("each month", room: room, most: u * 16))
                .padding(.leading, space.margin)
                .rises(0)
            Text(Say.whole(sub))
                .words()
                .padding(.top, u * 3.2)
                .padding(.horizontal, space.margin)
                .rises(1)
            GeometryReader { box in column(box.size.height) }
                .padding(.top, u * 4)
        }
        .padding(.top, space.top + u)
        .padding(.bottom, space.bottom)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    // MARK: The year from top to bottom

    private var months: Int { reigns.reduce(0) { $0 + $1.labels.count } }

    private func start(_ month: Int) -> Double { 0.3 + min(0.1, 1.1 / Double(months)) * Double(month) }

    private func column(_ height: CGFloat) -> some View {
        let row = height / (CGFloat(months) + 0.5 * CGFloat(reigns.count(where: \.isAfterGap)))
        // Few rows are high, and get larger labels
        let scale = min(1.5, max(min(1, row * 0.8 / space.text), row * 0.22 / space.text))
        let labels = reigns.flatMap(\.labels).map { Display.width($0, size: space.text * scale, weight: .bold, tracking: 0) }.max() ?? 0
        let left = space.margin + labels + space.u * 3
        return VStack(spacing: 0) {
            ForEach(reigns, id: \.first) { reign in
                ZStack(alignment: .topLeading) {
                    VStack(spacing: 0) {
                        ForEach(reign.labels.indices, id: \.self) { i in
                            Text(reign.labels[i])
                                .words(.bold, scale)
                                .frame(width: labels, height: row, alignment: .leading)
                                .enters(from: Pose(opacity: 0, x: -space.u * 3), after: start(reign.first + i), .settle(0.5))
                        }
                    }
                    .padding(.leading, space.margin)
                    if reign.name != nil {
                        let gap = min(space.unit, row * 0.1)
                        block(reign, size: CGSize(width: space.size.width - left, height: row * CGFloat(reign.labels.count) - gap), row: row - gap)
                            .padding(.top, gap / 2)
                            .padding(.leading, left)
                            .enters(from: Pose(x: space.size.width), after: start(reign.first), .settle(0.8))
                    }
                }
                .frame(maxWidth: .infinity, alignment: .topLeading)
                .padding(.top, reign.isAfterGap ? row * 0.5 : 0)
            }
        }
    }

    /// The picture stands beside the name. In a block about as high as it is wide it stands on top, and the name is its caption.
    private func block(_ reign: Reign, size: CGSize, row: CGFloat) -> some View {
        let u = space.unit, corner = min(u * 5, size.height * 0.4), left = u * 4.4, note = reign.streak
        let isOnTop = reign.photo != nil && size.height > size.width * 0.8
        let free = isOnTop ? size.height * 0.26 : size.height * 0.8 - (note == nil ? 0 : space.text * 1.2 + u * 2.8)
        func name(beside picture: CGFloat) -> Display.Fitted {
            Display.fill(reign.name ?? "", width: size.width - left - max(space.margin, picture + u * 3), height: free, most: u * 19)
        }
        // Two months are enough for the full width, so most pictures line up. A very long name takes some room from them, but a
        // face must not become a slice
        let wide = min(space.u * 34, max(row * 3, size.height / 1.9))
        let pictures = reign.photo == nil || isOnTop ? [0] : [1, 0.76, 0.56].map { max(size.height / 2.3, min(wide * $0, size.height * 1.5)) }
        let picture = pictures.first { name(beside: $0).size > min(6.5 * u, free * 0.4) } ?? pictures.last!
        let title = name(beside: picture)
        let words = VStack(alignment: .leading, spacing: u * 2.8) {
            Poster(title)
            if let note { Text(note).words(.bold) }
        }
        return ZStack(alignment: .leading) {
            Bubble(side: .leading, radius: corner, tail: min(u * 3, size.height * 0.3))
                .fill(reign.colour)
                .padding(.trailing, -corner)
            if isOnTop {
                VStack(alignment: .leading, spacing: 0) {
                    reign.photo.clipShape(UnevenRoundedRectangle(topLeadingRadius: corner, style: .circular))
                    words.padding(.vertical, u * 5).padding(.leading, left)
                }
            } else {
                words.padding(.leading, left)
                reign.photo.frame(width: picture).frame(maxWidth: .infinity, alignment: .trailing)
            }
        }
        .foregroundStyle(Palette.ink)
        .frame(width: size.width, height: size.height)
    }
}

/// Months in a row with the same person on top.
private struct Reign {
    let name: String?
    var labels: [String]
    /// "month" or "year"
    let unit: String
    /// Its first month, counted from the top of the card.
    let first: Int
    let isAfterGap: Bool
    let colour: Color
    let photo: Avatar?

    /// "5 months straight": from three on that is worth a line.
    var streak: String? { labels.count > 2 ? "\(labels.count) \(unit)s straight" : nil }

    /// "August to December: Ana Castellan, 5 months straight"
    var spoken: String? { name.map { [span + ": " + $0, streak].compactMap(\.self).joined(separator: ", ") } }

    /// "January and February", "August to December"
    private var span: String {
        func long(_ label: String) -> String { Say.months.first { $0.hasPrefix(label) } ?? label }
        return labels.count == 1 ? long(labels[0]) : long(labels[0]) + (labels.count == 2 ? " and " : " to ") + long(labels[labels.count - 1])
    }
}
