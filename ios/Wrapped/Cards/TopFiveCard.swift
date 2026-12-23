import SwiftUI

/// The five people with the most one-on-one messages. Every bar is as long as its count, measured from one edge. The first
/// row is taller: it also says how far ahead number one is.
struct TopFiveCard: StoryCard {
    static let look = CardLook(paper: Palette.cream, ink: Palette.ink, seconds: 9)
    let label: String

    private let people: [Ranked]
    private let title: String
    private let lead: String
    private let hasFaces: Bool
    @Environment(\.space) private var space

    init?(_ story: Story) {
        let top = story.topPeople.filter { !$0.name.isEmpty && $0.total > 0 }.prefix(5)
        guard top.count > 1 else { return nil }
        let most = top.map(\.total).max() ?? 1, colours = story.personColours
        people = top.map { person in
            Ranked(name: person.name, total: person.total, share: CGFloat(person.total) / CGFloat(most),
                   colour: colours[person.name] ?? Palette.coral, photo: story.hasPhoto(person.name) ? Avatar(story, person.name) : nil,
                   initials: story.initials[person.name] ?? Avatar.letters(of: person.name))
        }
        hasFaces = people.contains { $0.photo != nil }
        title = "Your top " + ["two", "three", "four", "five"][top.count - 2]

        let (a, b) = (top[0].total, top[1].total)
        if top.count > 2, a > top.dropFirst().reduce(0, { $0 + $1.total }) {
            lead = "More than #2 to #\(top.count) combined"
        } else if Double(a) >= 1.5 * Double(b) {
            lead = "\(Say.tenth(Double(a) / Double(b)))× as many as #2"
        } else {
            lead = a > b ? "\(Say.int(a - b)) ahead of #2" : "Tied with #2"
        }
        let ranking = people.enumerated().map { "Number \($0 + 1): \($1.name), \(Say.int($1.total))" }
        let spoken = lead.replacingOccurrences(of: "×", with: " times").replacingOccurrences(of: "#", with: "number ")
        label = "\(title) by one-on-one messages. \(ranking[0]). \(spoken). \(ranking.dropFirst().joined(separator: ". "))"
    }

    var body: some View {
        let u = space.unit
        VStack(alignment: .leading, spacing: 0) {
            Poster(title, size: Display.size(title, room: space.size.width - 2 * space.margin, most: u * 17))
                .rises(0)
                .padding(.leading, space.margin)
            Text(Say.whole("By one-on-one messages"))
                .words()
                .padding(.top, u * 2.6)
                .padding(.leading, space.margin)
                .rises(1)
            GeometryReader { box in rows(box.size.height) }
                .padding(.top, u * 3.4)
        }
        .padding(.top, space.top + u)
        .padding(.bottom, space.bottom)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    // MARK: Rows

    /// Where every bar starts: behind the pictures of number two and below.
    private var edge: CGFloat { hasFaces ? space.u * 19 : 0 }
    /// Where the longest bar ends.
    private var end: CGFloat { space.size.width - space.margin }

    private func rows(_ height: CGFloat) -> some View {
        let gap = space.unit * 2, tall: CGFloat = hasFaces ? 2.3 : 3, others = CGFloat(people.count - 1)
        let row = (height - gap * others) / (tall + others)
        return VStack(spacing: gap) {
            winner(row * tall)
            ForEach(1..<people.count, id: \.self) { runnerUp($0, row) }
        }
    }

    private func start(_ i: Int) -> Double { 0.28 + 0.12 * Double(i) }
    /// The words of a row wait until its bar is there to stand on.
    private func wordsStart(_ i: Int) -> Double { start(i) + 0.34 }

    /// The picture comes in from the side, and the bar slides out from behind it.
    private func row(_ i: Int, height: CGFloat, picture: CGFloat, @ViewBuilder words: () -> some View) -> some View {
        let length = (end - edge) * people[i].share, corner = space.u * 5, tail = space.u * 4.4
        return ZStack(alignment: .leading) {
            // Its left corners are round too, so they stay out of sight
            Bubble(side: .trailing, radius: corner, tail: tail)
                .fill(people[i].colour)
                .frame(width: length + corner)
                .offset(x: edge - corner)
                .enters(from: Pose(x: -edge - length - tail), after: start(i) + 0.06, .settle(0.8))
            if hasFaces {
                Face(person: people[i]).frame(width: picture).enters(from: Pose(x: -picture), after: start(i))
            }
            words()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .frame(height: height)
    }

    private func winner(_ height: CGFloat) -> some View {
        let u = space.unit, person = people[0]
        // A very long name takes some room from the picture
        let pictures = hasFaces ? [40, 34, 27].map { $0 * space.u } : [0]
        let picture = pictures.first { Display.fit(person.name, room: end - $0 - 8 * u, most: 9 * u, lines: 3).size > 8 * u } ?? pictures.last!
        let left = hasFaces ? picture + 4 * u : space.margin, room = end - left - 4 * u
        let small = u * (hasFaces ? 8.4 : 9), count = Display.size(person.total, room: room - 8 * u, most: small)
        // The lead stands on one line, a little larger than other text if there is room, or else on two
        let scale = Display.size(lead, room: room, most: space.text * 1.2, weight: .bold, tracking: 0) / space.text
        let free = height - u * (hasFaces ? 13 : 17) - 0.72 * small - space.text * 1.2 * (scale < 1 ? 2 : scale)
        let name = Display.fill(person.name, width: room, height: free)
        let from = Pose(opacity: 0, x: -3 * u), after = wordsStart(0)
        return row(0, height: height, picture: picture) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(alignment: .top, spacing: 0) {
                    Poster("1", size: small, digits: true)
                    Spacer()
                    CountUp(value: person.total, size: count, after: after - 0.1, alignment: .trailing)
                }
                .enters(from: from, after: after)
                Spacer(minLength: 0)
                Poster(name).enters(from: from, after: after + 0.07)
                Spacer(minLength: 0)
                Text(lead.replacingOccurrences(of: " #", with: "\u{A0}#"))
                    .words(.bold, max(1, scale))
                    .fixedSize(horizontal: scale >= 1, vertical: true)
                    .enters(from: from, after: after + 0.14)
            }
            .padding(.top, u * 4)
            .padding(.bottom, u * 3)
            .frame(width: room)
            .padding(.leading, left)
        }
    }

    private func runnerUp(_ i: Int, _ height: CGFloat) -> some View {
        let u = unit(height), place = place(i, height), count = count(height)
        return row(i, height: height, picture: edge) {
            ZStack(alignment: .leading) {
                Poster("\(i + 1)", size: u * 7, digits: true).offset(x: place.rank)
                Poster(place.words).centred(place.words.lines, size: place.words.size).offset(x: place.name)
                CountUp(value: people[i].total, size: count, after: wordsStart(i) - 0.1, alignment: .trailing)
                    .centred([Say.int(people[i].total)], size: count, digits: true)
                    .frame(width: place.end, alignment: .trailing)
            }
            .enters(from: Pose(opacity: 0, x: -3 * u), after: wordsStart(i))
        }
    }

    /// With only two or three people their rows are higher, and everything in them larger. Less so next to pictures: there the
    /// names need the width.
    private func unit(_ height: CGFloat) -> CGFloat { min(space.unit * (hasFaces ? 1.2 : 1.6), max(space.unit, height / 23)) }

    /// The size of the counts of number two and below.
    private func count(_ height: CGFloat) -> CGFloat {
        people.dropFirst().map { Display.size($0.total, room: space.u * 18.5, most: unit(height) * 5.6) }.min() ?? 1
    }

    private struct Place {
        var rank: CGFloat
        var name: CGFloat
        var words: Display.Fitted
        /// The right edge of the count.
        var end: CGFloat
    }

    /// The name stands on the bar or behind it, wherever it can be larger. The end of a bar never cuts through it.
    private func place(_ i: Int, _ height: CGFloat) -> Place {
        let u = unit(height), person = people[i], bar = (end - edge) * person.share
        let width = Display.width(Say.int(person.total), size: count(height), digits: true)
        // The same goes for the count: it moves onto a bar that would end in the middle of it
        let last = edge + bar > end - width - u && edge + bar < end + 3 * u ? edge + bar - 3 * u : end
        let free = last - width - 3 * u
        let inset = hasFaces ? 3 * u : space.margin
        let isOnBar = bar > inset + 5.6 * u
        let rank = isOnBar ? edge + inset : max(space.margin, edge + bar + 3 * u)
        func name(from left: CGFloat, to right: CGFloat) -> (left: CGFloat, words: Display.Fitted) {
            guard right - left > 8 * u else { return (left, Display.Fitted(lines: [], size: 0)) }
            return (left, Display.fill(person.name, width: right - left, height: height * 0.8, most: u * 8.8))
        }
        let inside = name(from: edge + inset + 7 * u, to: min(edge + bar - 2.5 * u, free))
        let behind = name(from: max(edge + bar + 3 * u, rank + 7 * u), to: free)
        let best = inside.words.size > behind.words.size ? inside : behind
        return Place(rank: rank, name: best.left, words: best.words, end: last)
    }
}

private struct Ranked {
    let name: String
    let total: Int
    /// Compared with the largest total.
    let share: CGFloat
    let colour: Color
    let photo: Avatar?
    let initials: String
}

/// A picture as high as its row, or initials in the colour of the person.
private struct Face: View {
    let person: Ranked

    var body: some View {
        if let photo = person.photo {
            photo
        } else {
            GeometryReader { box in
                Text(person.initials)
                    .font(.system(size: min(box.size.width, box.size.height) * 0.42, weight: .heavy))
                    .foregroundStyle(person.colour)
                    .frame(width: box.size.width, height: box.size.height)
            }
            .background(Palette.ink)
        }
    }
}

private extension View {
    /// Centred by its capitals and digits: what hangs below the line does not count.
    func centred(_ lines: [String], size: CGFloat, digits: Bool = false) -> some View {
        let below = Display.ink(lines, size: size, digits: digits).below
        return alignmentGuide(VerticalAlignment.center) { ($0.height - below) / 2 }
    }
}
