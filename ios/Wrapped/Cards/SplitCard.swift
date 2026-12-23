import SwiftUI

/// Who sent more: two round bubbles, their areas to scale. They swing in from both sides and bump into each other. Below them,
/// everything you wrote as a pile of novels.
struct SplitCard: StoryCard {
    static let look = CardLook(paper: Palette.ink, ink: Palette.cream, seconds: 8.5)
    let label: String

    private let head: String, note: String
    private let sent: Int, received: Int
    private let words: Int
    private let novels: Double
    /// "0.7 novels". nil: too little to compare.
    private let length: String?
    private let groupsIncluded: String
    @Environment(\.space) private var space

    init?(_ story: Story) {
        var (sent, received, place) = (story.direct?.sent, story.direct?.received, "One-on-one")
        if (sent ?? 0) == 0, (received ?? 0) == 0 {
            // Nothing one-on-one: the balance of everything there is
            (sent, received, place) = (story.sent, story.received, "Across your chats")
        }
        guard let sent, let received, sent >= 0, received >= 0, sent + received > 0 else { return nil }
        (self.sent, self.received) = (sent, received)
        let tilt = abs(Double(sent) / Double(sent + received) - 0.5), who = sent > received ? "you" : "they"
        switch tilt {
        case 0: head = "Perfectly even."
        case ...0.005: head = "Almost exactly even."
        case ...0.03: head = "Pretty close to even."
        default: head = "\(who.capitalized) did more of the talking."
        }
        note = tilt == 0 ? "\(place), there’s not one message in it." : "\(place), \(who) sent \(Say.int(abs(sent - received))) more."

        words = max(0, story.wordsSent ?? 0)
        novels = Double(words) / 80_000
        groupsIncluded = story.groupsIncluded
        switch novels {
        case ..<0.01: length = nil
        case ..<0.5: length = String(format: "%.0f%% of a novel", novels * 100)
        default:
            let count = novels < 10 ? Say.tenth(novels) : String(format: "%.0f", novels)
            length = "\(count) novel\(count == "1" ? "" : "s")"
        }
        var label = "\(head) \(place), you sent \(Say.count(sent, "message")) and received \(Say.int(received))"
        if words > 0 { label += ". \(Say.count(words, "word")) from you" + (length.map { ", about \($0)" } ?? "") + groupsIncluded }
        self.label = label
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            Poster(Display.fit(head, room: room, most: u * 13))
                .rises(0)
            Text(Say.whole(note))
                .words()
                .padding(.top, u * 2.4)
                .rises(1)
            GeometryReader { box in
                balls(in: box.size)
            }
            .padding(.vertical, u * 3)
            .padding(.horizontal, u * -2)
            if words > 0 { shelf(room) }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u * 2)
        // Books may stand lower than words
        .padding(.bottom, length == nil ? space.bottom + u * 2 : max(space.bottom * 0.6, u * 5))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    // MARK: Bubbles

    private struct Side {
        let who: String, count: Int, share: Double
        let paper: Color
        let isYou: Bool
    }

    private func balls(in room: CGSize) -> some View {
        let share = Double(sent) / Double(sent + received), u = space.unit
        let them = Side(who: "They sent", count: received, share: 1 - share, paper: Palette.cream, isYou: false)
        let you = Side(who: "You sent", count: sent, share: share, paper: Palette.coral, isYou: true)
        // The smaller one may be too small for its words. They stand next to it then
        let small = sent > received ? them : you
        let texts = [small.who, Say.roundPercent(small.share)].map { Display.width($0, size: space.text, weight: .bold, tracking: 0) }
        let wide = max(texts[0], texts[1], Display.width(Say.int(small.count), size: u * 9)) + u * 4.4
        let pair = Pair(room: room, share: share, least: space.text * 6.4, words: CGSize(width: wide, height: u * 10 + space.text * 2.4))
        return ZStack(alignment: .topLeading) {
            ball(them, at: pair.them, beside: small.isYou ? nil : pair.words, in: room)
            ball(you, at: pair.you, beside: small.isYou ? pair.words : nil, in: room)
        }
    }

    /// A bubble with its words in it, or beside it.
    private func ball(_ side: Side, at place: CGRect, beside: CGRect?, in room: CGSize) -> some View {
        let size = place.width, number = Say.int(side.count), u = space.unit
        return ZStack(alignment: .topLeading) {
            Ball(isMirrored: !side.isYou)
                .fill(side.paper)
                .frame(width: size, height: size)
                .overlay {
                    if beside == nil {
                        let most = Display.size(number, room: size * 0.84, most: size * 0.42)
                        say(side, number: most, scale: min(1.35, max(1, size / (u * 48))), alignment: .center)
                            .foregroundStyle(Palette.ink)
                    }
                }
                .offset(x: place.minX, y: place.minY)
            if let beside {
                say(side, number: u * 9, scale: 1, alignment: side.isYou ? .leading : .trailing)
                    // The bubbles may go past the margins, words may not
                    .padding(side.isYou ? .trailing : .leading, u * 2)
                    .frame(width: beside.width, height: beside.height, alignment: side.isYou ? .trailing : .leading)
                    .offset(x: beside.minX, y: beside.minY)
            }
        }
        .frame(width: room.width, height: room.height, alignment: .topLeading)
        .modifier(Swing(nail: UnitPoint(x: place.midX / max(1, room.width),
                                        y: (place.midY + u * (side.isYou ? -120 : 120)) / max(1, room.height))))
    }

    private func say(_ side: Side, number: CGFloat, scale: CGFloat, alignment: HorizontalAlignment) -> some View {
        let count = Say.int(side.count)
        return VStack(alignment: alignment, spacing: number * 0.1) {
            Text(side.who).words(.bold, scale)
            Poster(count, size: number)
                // The tail of a comma takes no room, unless it hangs right above the percentage
                .padding(.bottom, alignment == .center && side.count < 10_000 ? -Display.ink([count], size: number).below : 0)
            Text(Say.roundPercent(side.share)).words(.bold, scale)
        }
        .fixedSize()
    }

    // MARK: Words

    private func shelf(_ room: CGFloat) -> some View {
        let u = space.unit, unit = "\(Say.plural(words, "word")) from you", number = Say.int(words)
        let beside = Display.width(unit, size: space.text, weight: .bold, tracking: 0) + u * 2
        return VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .lastTextBaseline, spacing: u * 1.8) {
                Poster(number, size: Display.size(number, room: room - beside, most: u * 12))
                Text(unit).words(.bold)
            }
            .rises(8)
            Group {
                if let length {
                    Text("About \(Text(length).fontWeight(.black))\(groupsIncluded).\nOne novel = 80,000 words.")
                } else if !groupsIncluded.isEmpty {
                    Text("Groups included")
                }
            }
            .words(.medium)
            .padding(.top, u * 2)
            .rises(9)
            if length != nil {
                Pile(novels: novels, room: CGSize(width: room, height: space.v * 11))
                    .padding(.top, u * 4)
            }
        }
    }
}

/// Where the two bubbles lie: as large as the room allows, their areas to scale, and touching each other.
private struct Pair {
    private(set) var them = CGRect.zero, you = CGRect.zero
    /// Only if the smaller one has no room for its words.
    private(set) var words: CGRect?

    init(room: CGSize, share: Double, least: CGFloat, words size: CGSize) {
        // The bigger one lies at the top left and the smaller one at the bottom right. If you sent more, the picture is turned around
        let (a, b) = (CGFloat(max(share, 1 - share)).squareRoot(), CGFloat(min(share, 1 - share)).squareRoot())
        var scale = min(room.width, room.height) / (2 * a), big = CGRect.zero, small = CGRect.zero, height = CGFloat.zero
        repeat {
            scale *= 0.995
            let (r, s) = (a * scale, b * scale), hasRoom = 2 * s >= least
            let across = min(r + s, room.width - r - s - (hasRoom ? 0 : size.width))
            let down = max(0, (r + s) * (r + s) - across * across).squareRoot()
            big = CGRect(x: 0, y: 0, width: 2 * r, height: 2 * r)
            small = CGRect(x: r + across - s, y: r + down - s, width: 2 * s, height: 2 * s)
            words = nil
            height = max(big.maxY, small.maxY)
            if !hasRoom {
                // Beside the small one, but not on top of the big one
                let x = room.width - size.width, clear = r * 1.05
                let edge = r + max(0, clear * clear - (x - r) * (x - r)).squareRoot()
                words = CGRect(origin: CGPoint(x: x, y: max(edge, small.midY - size.height / 2)), size: size)
                height = max(height, words!.maxY)
            }
        } while height > room.height && scale > 1
        let isTurned = share > 0.5
        func place(_ rect: CGRect) -> CGRect {
            let y = rect.minY + (room.height - height) / 2
            return isTurned ? CGRect(x: room.width - rect.maxX, y: room.height - y - rect.height, width: rect.width, height: rect.height)
                : CGRect(origin: CGPoint(x: rect.minX, y: y), size: rect.size)
        }
        (them, you) = isTurned ? (place(small), place(big)) : (place(big), place(small))
        words = words.map(place)
    }
}

/// Swings a bubble in as if it hung on a long string. Where the two meet they push each other off: what would go too far comes
/// back. Later they part and touch again, very slowly.
private struct Swing: ViewModifier {
    /// Where the string is fastened: far above the bubble or far below it.
    let nail: UnitPoint
    @Environment(\.cardTime) private var time

    func body(content: Content) -> some View {
        content.rotationEffect(.degrees(-55 * away), anchor: nail)
    }

    private var away: Double {
        guard time.isFinite else { return 0 }
        let bump = abs(1 - Self.spring.value(target: 1.0, initialVelocity: 0, time: max(0, time - 0.15)))
        return bump + 0.006 * (1 - cos(2 * .pi * max(0, time - 2.4) / 5))
    }

    private static let spring = Spring(response: 0.9, dampingRatio: 0.74)
}

/// A round chat bubble.
private struct Ball: Shape {
    let isMirrored: Bool

    func path(in rect: CGRect) -> Path {
        var tail = CGAffineTransform(translationX: rect.minX, y: rect.minY).scaledBy(x: rect.width / 100, y: rect.height / 100)
        if isMirrored { tail = tail.translatedBy(x: 100, y: 0).scaledBy(x: -1, y: 1) }
        return Path(ellipseIn: rect).union(VectorPath("M74 84C80 96 90 102 104 103 96 96 92 86 92 72Z").path.applying(tail))
    }
}

/// One book for every novel, in piles. The last one has only the pages that are written.
private struct Pile: View {
    let novels: Double
    let room: CGSize

    private static let colours = [Palette.coral, Palette.sun, Palette.pink, Palette.teal, Palette.violet]

    var body: some View {
        let count = max(1, min(40, Int((novels - 0.05).rounded(.up))))
        // As high as it takes to make them look like books: about six times as long as they are thick
        let misfit = { (book: CGSize) in abs(log(book.width / book.height / 6)) }
        let levels = (1...8).min { misfit(size(count, levels: $0)) < misfit(size(count, levels: $1)) } ?? 1
        let book = size(count, levels: levels)
        HStack(alignment: .bottom, spacing: Self.gap) {
            ForEach(Array(stride(from: 0, to: count, by: levels)), id: \.self) { first in
                VStack(spacing: 0) {
                    ForEach((first..<min(first + levels, count)).reversed(), id: \.self) { i in
                        let part = i == count - 1 ? min(1, max(0.08, novels - Double(i))) : 1
                        let delay = 1.4 + Double(i) * min(0.1, 0.5 / Double(count))
                        let one = Book(colour: Self.colours[i % Self.colours.count], part: part, delay: delay)
                            .frame(width: book.width, height: book.height)
                            .scaleEffect(x: part == 1 && (i - first) % 2 == 1 ? -1 : 1)
                        // It takes up no more room than it has grown to, so the books above always rest on it
                        Reveal(after: delay, motion: .settle(0.5)) { there in
                            one.scaleEffect(y: max(0.001, there), anchor: .bottom)
                                .opacity(there > 0 ? 1 : 0)
                                .frame(height: (book.height + 1.5) * there, alignment: .bottom)
                        }
                    }
                }
            }
        }
        .frame(height: (book.height + 1.5) * CGFloat(levels), alignment: .bottom)
    }

    private static let gap: CGFloat = 6

    private func size(_ count: Int, levels: Int) -> CGSize {
        let piles = CGFloat((count + levels - 1) / levels)
        return CGSize(width: (room.width + Self.gap) / piles - Self.gap, height: min(room.height / CGFloat(levels), room.width / 7) - 1.5)
    }
}

/// A book that lies on its side, seen from below: its cover, and the pages in it.
private struct Book: View {
    let colour: Color
    /// How much of it is written.
    let part: Double
    let delay: Double

    var body: some View {
        GeometryReader { box in
            let wide = box.size.width, thick = box.size.height
            let left = thick * 0.4, right = wide - thick * 0.16, hollow = thick * 0.26
            let written = Palette.cream.overlay {
                VStack(spacing: 0) {
                    ForEach(0..<max(1, min(4, Int(thick / 10))), id: \.self) { _ in
                        Spacer(minLength: 0)
                        Palette.ink.opacity(0.28).frame(height: max(0.5, thick * 0.02))
                    }
                    Spacer(minLength: 0)
                }
                .padding(.leading, left + thick * 0.12)
            }
            Block(from: 0, to: wide, hollow: 0).fill(colour)
            ZStack {
                // Between the covers, where the pages end
                Palette.ink.padding(.leading, wide / 2).padding(.trailing, -1)
                if part < 1 {
                    Block(from: left, to: right, hollow: hollow).fill(Palette.ink.mix(with: Palette.cream, by: 0.25))
                    Reveal(after: delay + 0.1) { there in
                        written.clipShape(Block(from: left, to: left + (right - left) * part * there, hollow: hollow))
                    }
                } else {
                    written.clipShape(Block(from: left, to: right, hollow: hollow))
                }
            }
            .padding(.vertical, thick * 0.18)
        }
    }
}

/// Round on the left, where a book is bound, and hollow on the right, where it opens.
private struct Block: Shape {
    let from: CGFloat, to: CGFloat
    let hollow: CGFloat

    func path(in rect: CGRect) -> Path {
        let tall = rect.height, bend = from + tall * 0.4, back = from - tall * 0.13
        return Path { path in
            path.move(to: CGPoint(x: to, y: 0))
            path.addLine(to: CGPoint(x: bend, y: 0))
            path.addCurve(to: CGPoint(x: bend, y: tall), control1: CGPoint(x: back, y: 0), control2: CGPoint(x: back, y: tall))
            path.addLine(to: CGPoint(x: to, y: tall))
            path.addQuadCurve(to: CGPoint(x: to, y: 0), control: CGPoint(x: to - hollow, y: tall / 2))
        }
    }
}
