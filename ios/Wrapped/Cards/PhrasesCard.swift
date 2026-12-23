import SwiftUI

/// The phrases you text most, sent once more: one bubble after the other, each with how often you said it.
struct PhrasesCard: StoryCard {
    static let look = CardLook(paper: Palette.cream, ink: Palette.ink, seconds: 9)
    let label: String

    private let phrases: [Phrase]
    private let title: String
    private let key: String
    @Environment(\.space) private var space

    init?(_ story: Story) {
        let said = story.phrases.map { (text: $0.text.trimmingCharacters(in: .whitespacesAndNewlines), n: $0.n) }
            .filter { !$0.text.isEmpty && $0.n > 0 }.sorted { $0.n > $1.n }.prefix(5)
        guard let first = said.first else { return nil }
        phrases = said.enumerated().map { i, one in
            let long = one.text.count
            if i == 0 { return Phrase(one.text, count: one.n, lines: long <= 5 ? 1 : long <= 24 ? 2 : min(6, (long + 10) / 11)) }
            // Few phrases have more room, so they may take a second line sooner
            return Phrase(one.text, count: one.n, lines: (long - 1) / (said.count > 3 ? 24 : 12) + 1)
        }
        title = said.count > 1 ? "You kept saying" : "You kept saying this"
        let texts = "in \(Say.count(first.n, "text")) you sent\(story.groupsIncluded)"
        key = "×\(Say.int(first.n)) = \(texts)"
        let others = said.dropFirst().map { "\($0.text), in \(Say.int($0.n))" }
        label = "\(title): \(first.text), \(texts)." + (others.isEmpty ? "" : " Then " + others.joined(separator: "; ") + ".")
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            Poster(title, size: Display.size(title, room: room, most: u * 13))
                .rises(0)
            GeometryReader { box in
                chat(in: box.size)
            }
            HStack(alignment: .bottom, spacing: u * 4) {
                Text(key)
                    .words()
                    .enters(from: Pose(opacity: 0, y: 26), after: Sent.start(phrases.count - 1) + 0.14)
                Spacer(minLength: 0)
                TypingDots(size: u * 2.6)
                    .padding(.horizontal, u * 4.4)
                    .frame(height: u * 9.4)
                    .background(Palette.ink.opacity(0.13), in: Bubble(side: .trailing, radius: u * 4.7, tail: u * 5, style: .hook))
                    .pops(after: 0.12, from: .bottomTrailing)
                    .padding(.trailing, u * 1.5)
            }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, max(space.bottom, space.margin))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// The bubbles, as large as the room allows.
    private func chat(in room: CGSize) -> some View {
        let u = space.unit, right = u * 1.5, count = CGFloat(phrases.count)
        var scale: CGFloat = 1.7, sent = messages(scale, width: room.width - right)
        func free() -> CGFloat { room.height - sent[0].above - sent.map(\.height).reduce(0, +) }
        while scale > 0.3, free() < (count + 1) * u * 4 {
            scale -= 0.02
            sent = messages(scale, width: room.width - right)
        }
        let gap = free() / (count + 1)
        return VStack(alignment: .trailing, spacing: gap) {
            ForEach(sent.indices, id: \.self) { i in
                sent[i].modifier(Sent(index: i, steps: sent.map { $0.height + gap }))
            }
        }
        .padding(.top, sent[0].above + gap)
        .padding(.trailing, right)
        .frame(width: room.width, height: room.height, alignment: .topTrailing)
    }

    /// The first phrase is the largest. When there is not enough height, all shrink together.
    private func messages(_ scale: CGFloat, width: CGFloat) -> [Message] {
        let u = space.unit
        var first = CGFloat.infinity
        return phrases.enumerated().map { i, phrase in
            let isFirst = i == 0, chip = isFirst ? u * 7.4 : max(15, u * 5)
            // The other counts stand to the left of their bubbles, a little over the corner
            let room = width - (isFirst ? u * 2.5 : chip * (phrase.countWidth + 1.1)), over = isFirst ? 0 : Message.overlap
            let most = isFirst ? u * 20 * max(1, scale) : min(u * (12.7 - 0.5 * CGFloat(i)) * max(1, scale), first * (0.86 - 0.04 * CGFloat(i)))
            let size = min(most, room / (phrase.width + 2 * Message.side - over))
            if isFirst { first = size }
            return Message(phrase: phrase, rank: i, size: size * min(1, scale), chip: chip, u: u)
        }
    }
}

private struct Phrase {
    let lines: [String]
    let count: String
    /// The widest line, and the count, in parts of their size.
    let width: CGFloat, countWidth: CGFloat
    static let countTracking: CGFloat = -0.02

    init(_ text: String, count: Int, lines most: Int) {
        (lines, width) = Self.broken(text, into: most)
        self.count = "×" + Say.int(count)
        // Measured near its real size: the system font sets small type wider
        countWidth = Display.width(self.count, size: 20, tracking: Self.countTracking) / 20
    }

    /// `text` on at most `count` lines, the longest of them as short as possible, and the width of that one.
    private static func broken(_ text: String, into count: Int) -> (lines: [String], width: CGFloat) {
        let words = text.split(whereSeparator: \.isWhitespace)
        func line(_ range: Range<Int>) -> (lines: [String], width: CGFloat) {
            let line = words[range].joined(separator: " ")
            return ([line], Display.width(line, size: 100) / 100)
        }
        // The rest of the text from each word on: first on one line, then with one line more in every round
        var rest = words.indices.map { line($0..<words.count) }
        for _ in 1..<count {
            rest = words.indices.map { i in
                var best = rest[i]
                for next in words.indices.dropFirst(i + 1) {
                    let first = line(i..<next), width = max(first.width, rest[next].width)
                    if width < best.width { best = (first.lines + rest[next].lines, width) }
                    // The first line only gets longer from here
                    if first.width >= best.width { break }
                }
                return best
            }
        }
        return rest[0]
    }
}

/// A phrase in its bubble, with the count on the corner where a Tapback would be.
private struct Message: View {
    let phrase: Phrase
    let rank: Int
    let size: CGFloat
    let chip: CGFloat
    let u: CGFloat

    /// Margins of the words and the distance of their lines, in parts of the size.
    static let side: CGFloat = 0.56
    /// How far the count reaches into the bubble.
    static let overlap: CGFloat = 0.3
    private static let bottom: CGFloat = 0.54, leading: CGFloat = 0.92, capitals: CGFloat = 0.705
    private var top: CGFloat { rank == 0 ? 0.56 : 0.46 }

    private static let looks: [(paper: Color, ink: Color, chip: Color, chipInk: Color)] = [
        (Palette.cobalt, Palette.cream, Palette.coral, Palette.ink), (Palette.ink, Palette.lime, Palette.coral, Palette.ink),
        (Palette.coral, Palette.ink, Palette.ink, Palette.cream), (Palette.violet, Palette.cream, Palette.sun, Palette.ink),
        (Palette.teal, Palette.ink, Palette.ink, Palette.cream),
    ]

    /// Counted from the capitals to the baseline, so that a "g" does not make its bubble higher than the others.
    var height: CGFloat { size * (top + Self.capitals + CGFloat(phrase.lines.count - 1) * Self.leading + Self.bottom) }

    /// How far the count stands above the bubble.
    var above: CGFloat { rank == 0 ? chip * 1.8 - size * 0.32 + u * 0.5 : u * 1.6 }

    var body: some View {
        let look = Self.looks[rank], isFirst = rank == 0
        let ink = Display.ink(phrase.lines, size: size), above = above, overlap = size * Self.overlap
        Poster(Display.Fitted(lines: phrase.lines, size: size), leading: Self.leading)
            .foregroundStyle(look.ink)
            .offset(x: size * Self.side, y: size * (top + Self.capitals) - ink.above)
            .frame(width: ink.width + 2 * size * Self.side, height: height, alignment: .topLeading)
            .background(look.paper, in: Bubble(side: .trailing, radius: min(size * 0.9, u * 9), tail: min(size * (isFirst ? 0.62 : 0.8), u * 11), style: .hook))
            .overlay(alignment: .topLeading) {
                count(look.chip, look.chipInk)
                    .alignmentGuide(.leading) { isFirst ? u * 2.5 : $0.width - overlap }
                    .alignmentGuide(.top) { _ in above }
            }
    }

    private func count(_ paper: Color, _ ink: Color) -> some View {
        Text(phrase.count)
            .font(.system(size: chip, weight: .black))
            .tracking(Phrase.countTracking * chip)
            .foregroundStyle(ink)
            .fixedSize()
            .padding(.horizontal, chip * 0.55)
            .frame(height: chip * 1.8)
            .background(paper, in: .capsule)
            .background(Palette.cream, in: Capsule().inset(by: -u * 0.8))
            .pops(after: Sent.start(rank) + 0.16)
    }
}

/// Like a message that was just sent: it grows out of its tail, and pushes up the ones before it by as much as it has grown.
private struct Sent: ViewModifier {
    let index: Int
    /// The height of every message, with the gap below it.
    let steps: [CGFloat]
    @Environment(\.cardTime) private var time

    static func start(_ index: Int) -> Double { 0.35 + 0.28 * Double(index) }

    func body(content: Content) -> some View {
        let push = steps.indices.dropFirst(index + 1).reduce(0) { $0 + steps[$1] * (1 - Motion.land(time, after: Self.start($1))) }
        content
            .pops(after: Self.start(index), from: .bottomTrailing)
            .offset(y: push)
    }
}
