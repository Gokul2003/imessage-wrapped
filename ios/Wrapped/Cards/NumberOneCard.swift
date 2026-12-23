import SwiftUI

/// The reveal. Somebody is typing, the bubble opens and it is them, and their name grows in front of the picture. A heap of
/// messages comes down, and the number runs up. Without a picture the name takes its place, as tall as the phone allows.
struct NumberOneCard: StoryCard {
    static let look = CardLook(paper: Palette.violet, ink: Palette.cream, seconds: 8.5)
    let label: String

    private let name: String
    private let total: Int
    /// "messages between you two."
    private let between: String
    /// "That’s 36% of your one-on-one messages, about 18 a day."
    private let share: String?
    private let face: Avatar?
    @Environment(\.space) private var space
    @Environment(StoryPlayer.self) private var player: StoryPlayer?

    init?(_ story: Story) {
        guard let one = story.numberOne, !one.name.isEmpty, one.total > 0 else { return nil }
        name = one.name
        total = one.total
        between = "\(Say.plural(one.total, "message")) between you two."
        var parts: [String] = []
        if let share = one.share, share > 0 { parts.append("\(Say.percent(share)) of your one-on-one messages") }
        // The newcomer card gives this person's pace since the first message; two daily averages would confuse
        let isNew = story.newcomerPace != nil && story.newcomer?.name == one.name
        if let pace = one.perDay, pace >= 1, !isNew { parts.append("about \(Say.int(pace)) a day") }
        share = parts.isEmpty ? nil : "That’s \(parts.joined(separator: ", "))."
        face = story.hasPhoto(one.name) ? Avatar(story, one.name) : nil
        label = ["Your number one is \(one.name), \(Say.int(one.total)) \(between)", share].compactMap { $0 }.joined(separator: " ")
    }

    var body: some View {
        let u = space.unit, v = space.v, room = space.size.width - 2 * space.margin
        let heap = min(space.u * 29, v * 16)
        VStack(alignment: .leading, spacing: 0) {
            if face == nil {
                // Next to a long line there is not room for all of the messages
                ViewThatFits(in: .horizontal) {
                    ForEach(0..<4) { first in
                        HStack(spacing: u * 3) {
                            opening
                            Spacer(minLength: 0)
                            air(from: first)
                        }
                    }
                }
            } else {
                opening
            }
            if let face {
                let lines = Lettering.lines(name, room: room, most: min(u * 38, v * 19.5), tall: v * 26)
                Portrait(face: face, u: u)
                    .padding(EdgeInsets(top: u * 4.5, leading: u, bottom: 0.4 * lines[0].box.minY, trailing: u))
                GrowingName(lines: lines, gap: u * 2.4, border: u * 1.8, after: 1.05)
            } else {
                TallName(lines: Lettering.lines(name, room: room, most: u * 76), u: u)
                    .padding(.top, u * 2)
            }
            CountUp(value: total, size: Display.size(total, room: room * 0.92, most: min(u * 23, v * 12.5)), after: 1.55)
                .padding(.top, u * 5.5)
                .rises(11)
            Text(between)
                .words(.bold, 1.15)
                .padding(.top, u * 2.6)
                .rises(11.7)
            if let share {
                Text(Say.whole(share))
                    .words()
                    .padding(.top, u * 0.6)
                    .rises(12.3)
            }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top)
        .padding(.bottom, heap)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background { Heap(u: space.u, sunk: space.u * 29 - heap) }
    }

    /// It answers what was picked on the card before.
    private var opening: some View {
        var line = "Your #1 is"
        if let guess = player?.guess {
            let wrong = guess.name.count > 11 ? "Not quite" : "Not " + guess.name.replacing(/\.$/, with: "")
            line = "\(guess.isRight ? "You called it" : wrong). It’s"
        }
        return Text(line).words(.heavy, 1.45).rises(0)
    }

    /// Up to three messages that are still in the air.
    private func air(from first: Int) -> some View {
        let u = space.unit
        return ForEach(first..<3, id: \.self) { i in
            Sway(seconds: 5, after: 2.4 + Double(i) * 0.5) { sway in
                Message(width: u * [7.5, 16, 11][i], colour: [Palette.cream, Palette.coral, Palette.teal][i], turn: [-1, -10, 17][i], dots: i == 1)
                    .offset(y: u * sway)
            }
            .pops(after: 1.3 + Double(i) * 0.1)
        }
    }
}

// MARK: The picture

/// Somebody is typing.
private struct Typing: View {
    let u: CGFloat
    static func size(_ u: CGFloat) -> CGSize { CGSize(width: u * 27, height: u * 18) }

    var body: some View {
        Bubble(side: .leading, radius: u * 8, tail: u * 6, style: .hook)
            .fill(Palette.pink)
            .overlay { TypingDots(size: u * 3.4) }
            .frame(width: Self.size(u).width, height: Self.size(u).height)
    }
}

/// The bubble opens into the picture.
private struct Portrait: View {
    let face: Avatar
    let u: CGFloat
    @Environment(\.cardTime) private var time

    var body: some View {
        GeometryReader { box in
            let open = Motion.settle(0.75)(time, after: 0.85), tilt = Motion.land(time, after: 0.9), small = Typing.size(u)
            let width = small.width + (box.size.width - small.width) * open
            let height = small.height + (box.size.height - small.height) * open
            let shape = RoundedRectangle(cornerRadius: u * (8 + 3 * open))
            // The name stands in front of the lower edge. In a flat frame it would hide the mouth, so there the face moves up
            let up = max(0, 0.6 * box.size.width - box.size.height) * open
            Sway(seconds: 6, after: 2.4) { sway in
                ZStack(alignment: .bottomLeading) {
                    shape.fill(Palette.pink)
                        .frame(width: width, height: height)
                        .rotationEffect(.degrees(3.5 * tilt + 0.7 * sway))
                    Typing(u: u)
                        .scaleEffect(max(0.001, 1 - open * 1.6), anchor: .bottomLeading)
                        .opacity(max(0, 1 - open * 2.5))
                    face
                        .frame(width: width, height: height + up)
                        .frame(width: width, height: height, alignment: .bottom)
                        .clipShape(shape)
                        .opacity(min(1, open * 1.8))
                }
                .frame(width: box.size.width, height: box.size.height, alignment: .bottomLeading)
            }
        }
        .pops(after: 0.2, from: .bottomLeading)
    }
}

// MARK: The name

/// A line of a name as drawings, one for each letter, so that they can grow one by one and be set taller than the font makes
/// them. They stand on y = 0.
private struct Lettering {
    private(set) var letters: [Path] = []
    /// An emoji has no outline and stays text. `x` is its middle.
    private(set) var emoji: [(text: String, x: CGFloat)] = []
    let size: CGFloat
    /// The ink of all of it.
    private(set) var box = CGRect.null

    init(_ text: String, size: CGFloat) {
        self.size = size
        let look: [NSAttributedString.Key: Any] = [.font: Display.font(size), .tracking: Display.tracking * size]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: look))
        var found: [(index: CFIndex, path: Path)] = []
        for run in CTLineGetGlyphRuns(line) as! [CTRun] {
            let count = CTRunGetGlyphCount(run), all = CFRange()
            var glyphs = [CGGlyph](repeating: 0, count: count), places = [CGPoint](repeating: .zero, count: count)
            var indices = [CFIndex](repeating: 0, count: count)
            CTRunGetGlyphs(run, all, &glyphs)
            CTRunGetPositions(run, all, &places)
            CTRunGetStringIndices(run, all, &indices)
            let font = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName] as! CTFont
            if CTFontGetSymbolicTraits(font).contains(.traitColorGlyphs) {
                let range = CTRunGetStringRange(run), width = CTRunGetTypographicBounds(run, all, nil, nil, nil)
                emoji.append(((text as NSString).substring(with: NSRange(location: range.location, length: range.length)), places[0].x + width / 2))
                box = box.union(CGRect(x: places[0].x, y: -size * 0.7, width: width, height: size * 0.7))
                continue
            }
            for i in 0..<count {
                // Letters grow upwards in a font, the screen counts downwards
                let flip = CGAffineTransform(a: 1, b: 0, c: 0, d: -1, tx: places[i].x, ty: 0)
                guard let path = CTFontCreatePathForGlyph(font, glyphs[i], nil), !path.isEmpty else { continue }
                found.append((indices[i], Path(path).applying(flip)))
                box = box.union(found[found.count - 1].path.boundingRect)
            }
        }
        // In the order they are read, also from right to left
        letters = found.sorted { $0.index < $1.index }.map(\.path)
        if box.isNull { box = CGRect(x: 0, y: -size, width: size, height: size) }
    }

    /// The lines of a name, each as large as the width allows, and together no higher than `tall`.
    static func lines(_ name: String, room: CGFloat, most: CGFloat, tall: CGFloat = .infinity) -> [Lettering] {
        let two = Display.fit(name, room: room, most: most)
        // A long name gets a third line before it gets small
        let best = two.size < most * 0.25 ? Display.fit(name, room: room, most: most, lines: 3) : two
        let lines = best.lines.map { Lettering($0, size: min(Display.size($0, room: room, most: most), best.size * 1.7)) }
        let over = lines.reduce(0) { $0 + $1.box.height } / tall
        return over > 1 ? zip(best.lines, lines).map { Lettering($0, size: $1.size / over) } : lines
    }
}

/// The letters of one line. They grow out of their baseline, one every `step` seconds.
private struct Letters: Shape {
    let line: Lettering
    let stretch: CGFloat
    var bounce = 1.0
    var time = Double.infinity
    var after = 0.0
    var step = 0.0

    func path(in rect: CGRect) -> Path {
        var all = Path()
        for (i, letter) in line.letters.enumerated() {
            let start = after + step * Double(i)
            let grown = bounce * Motion.land(time, after: start) + (1 - bounce) * Motion.settle(0.6)(time, after: start)
            // A letter without any height would still have a border
            if grown > 0 { all.addPath(letter, transform: CGAffineTransform(scaleX: 1, y: stretch * grown)) }
        }
        return all.offsetBy(dx: -line.box.minX, dy: -line.box.minY * stretch)
    }
}

private struct GrowingName: View {
    let lines: [Lettering]
    var stretch: CGFloat = 1
    /// How much they overshoot, in parts of `.land`. Tall letters would hit the line above.
    var bounce = 1.0
    let gap: CGFloat
    /// A border in the colour of the card, for a name that stands in front of a picture.
    var border: CGFloat = 0
    let after: Double
    @Environment(\.cardTime) private var time

    var body: some View {
        // A long name does not take longer
        let step = min(0.045, 0.55 / Double(lines.reduce(1) { $0 + $1.letters.count }))
        VStack(alignment: .leading, spacing: gap) {
            ForEach(lines.indices, id: \.self) { i in
                let line = lines[i], start = after + step * Double(lines[..<i].reduce(0) { $0 + $1.letters.count })
                let letters = Letters(line: line, stretch: stretch, bounce: bounce, time: time, after: start, step: step)
                letters.fill(Palette.lime)
                    .background { letters.stroke(Palette.violet, style: StrokeStyle(lineWidth: border * 2, lineJoin: .round)) }
                    .overlay {
                        ForEach(line.emoji.indices, id: \.self) { e in
                            Text(line.emoji[e].text)
                                .font(.system(size: line.size * min(1, 0.8 * stretch)))
                                .fixedSize()
                                .position(x: line.emoji[e].x - line.box.minX, y: (-line.box.minY - line.size * 0.35) * stretch)
                                .pops(after: start + step * Double(line.letters.count))
                        }
                    }
                    .frame(width: line.box.width, height: line.box.height * stretch)
            }
        }
    }
}

/// The name takes all the height there is. What it cannot take without looking odd, its last line fills once more, and once
/// more, flatter each time.
private struct TallName: View {
    let lines: [Lettering]
    let u: CGFloat

    var body: some View {
        GeometryReader { box in
            let gap = u * 3, natural = lines.reduce(0) { $0 + $1.box.height }, last = lines[lines.count - 1]
            let free = box.size.height - gap * CGFloat(lines.count - 1)
            let most: CGFloat = lines.count > 1 ? 2.2 : 3
            let left = free - natural * most - gap * 3
            let echoes = left > last.box.height * 0.85 && !last.letters.isEmpty
            let stretch = echoes ? most : min(3.6, free / natural)
            VStack(alignment: .leading, spacing: gap) {
                GrowingName(lines: lines, stretch: stretch, bounce: 0.4, gap: gap, after: 0.8)
                    .background(alignment: .topLeading) {
                        // Until the first letter stands there, somebody is typing
                        Reveal(after: 0.75, motion: .settle(0.35)) { gone in
                            Typing(u: u).scaleEffect(max(0.001, 1 - gone), anchor: .bottomLeading)
                        }
                        .pops(after: 0.2, from: .bottomLeading)
                        .offset(y: lines[0].box.height * stretch - Typing.size(u).height)
                    }
                if echoes {
                    ForEach(0..<3) { i in
                        let height = left * [0.55, 0.3, 0.15][i]
                        Letters(line: last, stretch: height / last.box.height)
                            .fill([Color(hex: 0x9F78FF), Color(hex: 0x8A58FF), Color(hex: 0x7A3FFF)][i])
                            .frame(width: last.box.width, height: height)
                            .enters(from: Pose(opacity: 0, y: -height), after: 1.5 + Double(i) * 0.1)
                    }
                }
            }
        }
    }
}

// MARK: The heap

/// One of the messages that fly about.
private struct Message: View {
    let width: CGFloat
    let colour: Color
    let turn: Double
    let dots: Bool

    var body: some View {
        // The tail is on the side that hangs lower
        Bubble(side: turn > 0 ? .trailing : .leading, radius: width * 0.27, tail: width * 0.2)
            .fill(colour)
            .overlay {
                if dots {
                    HStack(spacing: width * 0.09) { ForEach(0..<3) { _ in Circle().fill(Palette.ink).frame(width: width * 0.13) } }
                }
            }
            .frame(width: width, height: width * 0.68)
            .rotationEffect(.degrees(turn))
    }
}

/// Messages fall from above the card and pile up along its bottom edge.
private struct Heap: View {
    let u: CGFloat
    /// How far the heap sinks below the edge, on a phone that is short.
    let sunk: CGFloat
    @Environment(\.cardTime) private var time

    var body: some View {
        GeometryReader { box in
            ForEach(Self.pieces.indices, id: \.self) { i in
                let piece = Self.pieces[i]
                let (up, turn) = Self.fall(time - 0.7 - 0.014 * Double(i) - 0.025 * Double(i * 5 % 7))
                // Those that nothing lies on may show their dots
                Message(width: piece.width * u, colour: piece.colour, turn: piece.turn, dots: i > 8 && i % 2 == 1)
                    .rotationEffect(.degrees(turn))
                    .position(x: piece.x * u, y: (1 - up) * box.size.height - piece.y * u + sunk)
            }
        }
    }

    /// How high above its place, in parts of the height of the card, and how much further turned: it falls, and hops once.
    private static func fall(_ time: Double) -> (up: Double, turn: Double) {
        let drop = 0.55, hop = 0.2
        if time < drop {
            let way = max(0, time) / drop
            return (1.2 * (1 - way * way), 200 * (1 - way))
        }
        let part = min(1, (time - drop) / hop)
        return (0.035 * part * (1 - part), -5 * sin(.pi * part))
    }

    /// In parts of the card's width, `y` from the bottom edge. In the order they fall: the later ones lie in front.
    private static let pieces: [(x: CGFloat, y: CGFloat, width: CGFloat, turn: Double, colour: Color)] = [
        (3, 2, 24, 10, Palette.sun), (20, 1, 24, -16, Palette.teal), (38, 2.5, 24, 12, Palette.cream),
        (56, 1, 24, -10, Palette.coral), (75, 2, 24, 14, Palette.pink), (94, 1.5, 24, -12, Palette.cobalt),
        (-2, 9, 20, 20, Palette.teal), (13, 9, 21, -14, Palette.pink), (30, 9.5, 20, 14, Palette.cobalt), (48, 8, 22, -16, Palette.sun),
        (66, 10, 21, 22, Palette.teal), (84, 8, 22, -12, Palette.coral), (102, 10, 20, 16, Palette.cream),
        (7, 16.5, 18, 20, Palette.coral), (24, 15.5, 14, -34, Palette.cream), (39, 17, 18, -10, Palette.teal),
        (56.5, 18.5, 14, 26, Palette.pink), (73, 16.5, 19, -16, Palette.cobalt), (95, 17.5, 17, 12, Palette.sun),
    ]
}
