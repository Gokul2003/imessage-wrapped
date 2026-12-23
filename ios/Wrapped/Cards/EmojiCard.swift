import SwiftUI

/// The emoji of the year, as large as the phone allows. Below it, how often it was used and the ones that came after it.
struct EmojiCard: StoryCard {
    static let look = CardLook(paper: Palette.pink, ink: Palette.ink, seconds: 8)
    let label: String

    private let first: Story.Emoji.Rank
    private let rest: [Story.Emoji.Rank]
    /// What the number counts.
    private let line: String
    private let isFarAhead: Bool
    private let foot: String?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let emoji = story.emoji else { return nil }
        let top = emoji.top.filter { !$0.e.isEmpty && $0.n > 0 }.sorted { $0.n > $1.n }
        guard let first = top.first else { return nil }
        self.first = first
        rest = Array(top.dropFirst().prefix(4))
        let sent = emoji.scope == "sent"
        let what = emoji.unit == "texts" ? Say.plural(first.n, "text") + (sent ? " you sent had it" : " had it")
            : Say.plural(first.n, "time") + (sent ? " you sent it" : " in your chats")
        line = what + story.groupsIncluded + "."
        isFarAhead = rest.first.map { first.n >= 2 * $0.n } ?? false
        if let total = emoji.total, total > 0, let kinds = emoji.distinct, kinds > 1 {
            foot = "\(Say.int(total)) emoji\(sent ? " sent" : ""), \(Say.int(kinds)) different ones."
        } else {
            foot = nil
        }
        var label = "Your go-to emoji is \(first.e): \(Say.int(first.n)) \(line)"
        if isFarAhead { label += " Nothing else came close." }
        if !rest.isEmpty { label += " Next: " + rest.map { "\($0.e) \(Say.int($0.n))" }.joined(separator: ", ") + "." }
        self.label = label + (foot.map { " " + $0 } ?? "")
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        let title = "Your go-to emoji"
        VStack(alignment: .leading, spacing: 0) {
            Poster(title, size: Display.size(title, room: room, most: u * 14))
                .rises(0)
            Hero(emoji: first.e)
                .padding(.horizontal, -space.margin)
                .padding(.vertical, u * 2)
            CountUp(value: first.n, size: Display.size(first.n, room: room, most: space.v * (rest.isEmpty ? 36 : space.isTall ? 28 : 24)), after: 0.55)
                .rises(4)
            Text(line + (isFarAhead && space.isTall ? "\nNothing else came close." : ""))
                .words(.bold)
                .padding(.top, u * 3)
                .rises(5.5)
            if !rest.isEmpty {
                ranks.padding(.top, u * 4)
            }
            if let foot {
                Text(foot)
                    .words()
                    .padding(.top, u * 3)
                    .rises(9.5)
            }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, max(space.bottom, space.margin))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// The runners-up in one pill, all numbers in one size.
    private var ranks: some View {
        let u = space.unit, count = CGFloat(rest.count), height = u * 14
        let width = (space.size.width - 2 * space.margin) * min(1, count * 0.36)
        let numbers = rest.map { Say.compact($0.n) }
        let size = Display.size(numbers.joined(), room: width - count * u * 9.4 - (count + 1) * u * 2.6, most: u * 6.4)
        return HStack(spacing: 0) {
            ForEach(rest.indices, id: \.self) { i in
                Spacer(minLength: 0)
                HStack(spacing: u * 1.4) {
                    Poster(rest[i].e, size: u * 8)
                    Poster(numbers[i], size: size)
                }
                .pops(after: 1 + 0.08 * Double(i))
            }
            Spacer(minLength: 0)
        }
        .frame(width: width, height: height)
        .foregroundStyle(Palette.pink)
        .background(alignment: .leading) {
            // A dot that grows into a pill
            Reveal(after: 0.92, motion: .settle(0.65)) { part in
                Capsule().fill(Palette.ink).frame(width: width * part, height: min(height, width * part))
            }
        }
    }
}

/// The emoji, thrown in from below. When it lands, small copies fly out from behind it and drift in the corners.
private struct Hero: View {
    let emoji: String
    @Environment(\.space) private var space

    /// Round faces leave their corners empty. Anything else can reach into them: it is drawn smaller, with smaller copies,
    /// and swings less.
    private var isFace: Bool {
        let faces: [ClosedRange<UInt32>] = [0x2639...0x263A, 0x1F600...0x1F644, 0x1F910...0x1F917, 0x1F920...0x1F92F, 0x1F970...0x1F97A,
                                            0x1F9D0...0x1F9D0, 0x1FAE0...0x1FAE5, 0x1FAE8...0x1FAE9]
        let parts = emoji.unicodeScalars.filter { $0.value != 0xFE0F }
        return parts.count == 1 && faces.contains { $0.contains(parts.first!.value) }
    }

    /// The corner a copy drifts in, its size and its tilt.
    private static let copies: [(x: CGFloat, y: CGFloat, size: CGFloat, turn: Double)] = [
        (-1, -0.84, 9, -16), (1, -0.94, 12, 14), (-1, 0.94, 11, 12), (1, 1, 8, -12),
    ]

    var body: some View {
        GeometryReader { box in
            let width = box.size.width, height = box.size.height, isFace = isFace
            let size = isFace ? min(width * 0.9, height * 1.06) : min(width * 0.84, height * 0.88)
            let scale = space.unit * (isFace ? 1 : height > width ? 0.8 : 0.6)
            ZStack {
                ForEach(Self.copies.indices, id: \.self) { i in
                    let copy = Self.copies[i], side = copy.size * scale, after = 0.62 + 0.08 * Double(i)
                    let x = copy.x * (width / 2 - side / 2 - space.u * 3.5), y = copy.y * (height - side) / 2
                    let small = Poster(emoji, size: side)
                    Sway(seconds: 3.6, after: after) { swing in
                        small
                            .rotationEffect(.degrees(copy.turn + 6 * swing))
                            .offset(y: copy.x * space.unit * 1.2 * swing)
                    }
                    .enters(from: Pose(width: 0, height: 0, x: -x * 0.6, y: -y * 0.6), after: after, .land)
                    .offset(x: x, y: y)
                }
                // Apple's bitmaps have a stray pixel in some corners
                let big = Poster(emoji, size: size).clipShape(.rect(cornerRadius: size * 0.04))
                Sway(seconds: 3.6, after: 0.8) { swing in
                    big.rotationEffect(.degrees(9 - (isFace ? 5 : 3) * swing))
                }
                .modifier(Throw(far: space.size.height * 0.9, over: space.unit * 2.4))
            }
            .frame(width: width, height: height)
        }
    }
}

/// Up from below the screen, `over` too high, back down, and a squash on landing.
private struct Throw: ViewModifier {
    let far: CGFloat
    let over: CGFloat
    @Environment(\.cardTime) private var time

    func body(content: Content) -> some View {
        let way = Motion.even(0.44)(time, after: 0.18), left = 1 - way * (1 + sqrt(over / (far + over)))
        let landed = Motion.land(time, after: 0.62), squash = 4 * landed * (1 - landed)
        content
            .rotationEffect(.degrees(-100 * (1 - way)))
            .scaleEffect(x: 1 + 0.04 * squash, y: 1 - 0.06 * squash, anchor: .bottom)
            .offset(y: (far + over) * left * left - over)
    }
}
