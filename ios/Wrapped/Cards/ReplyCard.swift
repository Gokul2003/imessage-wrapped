import SwiftUI

/// How long your replies take and how long theirs do, as a race. Two bubbles come in from the left at the same pace, each as
/// long as its time, so the quicker one is there first. The headline asks who it will be, and has the answer when both are in.
struct ReplyCard: StoryCard {
    static let look = CardLook(paper: Palette.teal, ink: Palette.ink, seconds: 8.5)
    let label: String

    private let you: Double, them: Double
    private let isTie: Bool
    /// Two lines.
    private let answer: String
    /// The one you answer quickest, among those you text a lot.
    private let quickest: (face: Avatar, name: String, time: String)?
    private let typical: String
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let reply = story.reply, let you = reply.youSec, let them = reply.themSec, you > 0, them > 0 else { return nil }
        self.you = you
        self.them = them
        isTie = Say.span(you) == Say.span(them)
        answer = isTie ? "A dead\nheat." : "\(you < them ? "You" : "They") win by\n\(Say.spanWords(abs(you - them)))."
        quickest = reply.fastest.flatMap { $0.sec > 0 && !$0.name.isEmpty ? (Avatar(story, $0.name), $0.name, Say.spanWords($0.sec)) : nil }
        var typical = "the median"
        if let mine = reply.youN, let theirs = reply.themN, mine > 0, theirs > 0 {
            typical += " of \(Say.count(mine, "reply", "replies")) from you and \(Say.int(theirs)) from them"
        }
        self.typical = typical
        var label = "Typical reply time, one-on-one. \(answer.replacingOccurrences(of: "\n", with: " ")) Your typical reply takes \(Say.spanWords(you)), theirs takes \(Say.spanWords(them)). "
        if let quickest { label += "Of the people you text a lot, you’re quickest with \(quickest.name): \(quickest.time). " }
        self.label = label + "Typical means \(typical)."
    }

    private var isTall: Bool { space.isTall }

    var body: some View {
        let u = space.unit
        VStack(alignment: .leading, spacing: 0) {
            Text(Say.whole("Typical reply time, one-on-one"))
                .words(.bold)
                .rises(0)
            Headline(question: large("Who’s faster\nto reply?"), answer: large(answer), step: u * 40)
                .padding(.top, u * (isTall ? 3 : 2))
            VStack(spacing: u * 4) {
                Lane(who: "You", seconds: you, slowest: max(you, them), isFirst: !isTie && you < them, paper: Palette.ink, ink: Palette.cream)
                Lane(who: "Them", seconds: them, slowest: max(you, them), isFirst: !isTie && them < you, paper: Palette.cream, ink: Palette.ink)
            }
            .padding(.horizontal, -space.margin)
            .padding(.top, u * (isTall ? 7.5 : 6))
            .padding(.bottom, u * (isTall ? 6 : 4.5))
            notes(u)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, space.bottom + u * 2)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func large(_ text: String) -> Display.Fitted {
        let lines = text.components(separatedBy: "\n"), room = space.size.width - 2 * space.margin
        return Display.Fitted(lines: lines, size: lines.map { Display.size($0, room: room, most: space.unit * (isTall ? 21 : 15)) }.min()!)
    }

    // MARK: Who you answer quickest

    private func notes(_ u: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: u * 3) {
            if let quickest {
                let face = u * 16, gap = u * 3.4, scale = isTall ? 1.1 : 1
                HStack(spacing: gap) {
                    quickest.face.circle(face)
                    Text("Of the people you text a lot, you’re quickest with \(bold(quickest.name, room: space.size.width - 2 * space.margin - face - gap, most: space.text * scale)) \(quickest.time.replacingOccurrences(of: " ", with: "\u{A0}")).")
                        .words(.semibold, scale)
                }
                .rises(10.5)
            }
            Text("Typical = \(typical).")
                .words(.semibold)
                .rises(11.5)
        }
    }

    /// The name inside a sentence. It gets smaller before one of its words has to be broken.
    private func bold(_ name: String, room: CGFloat, most: CGFloat) -> Text {
        let words = name.split(separator: " ").map(String.init)
        // A phone number stays on one line, and an emoji with the word before it
        let whole = words.dropFirst().reduce(words.first ?? "") {
            $0 + ($1.contains(where: \.isLetter) ? " " + $1 : "\u{A0}" + $1.replacingOccurrences(of: "-", with: "\u{2011}"))
        }
        let size = whole.split { $0 == " " || $0 == "-" }.map { Display.size($0 + "-:", room: room, most: most, tracking: 0) }.min() ?? most
        // Isolated, or a name in Arabic or Hebrew would pull the number behind it to its other side
        return Text("\u{2068}\(whole)\u{2069}:").font(.system(size: size, weight: .black))
    }
}

/// The question, and when the race is over the answer. Both roll up behind an edge, like the digits of a counter.
private struct Headline: View {
    let question: Display.Fitted, answer: Display.Fitted
    let step: CGFloat
    @Environment(\.cardTime) private var time

    var body: some View {
        let asked = Motion.settle(0.7)(time, after: 0.1), answered = Motion.settle(0.7)(time, after: 1.35)
        ZStack(alignment: .topLeading) {
            Poster(question).offset(y: (1 - asked - answered) * step)
            Poster(answer).offset(y: (1 - answered) * step)
        }
        .mask { Rectangle().padding(-2) }
    }
}

/// One runner: a bubble from the left edge of the screen, and on it the time, which runs up on the way.
private struct Lane: View {
    let who: String
    let seconds: Double
    let slowest: Double
    let isFirst: Bool
    let paper: Color, ink: Color
    @Environment(\.space) private var space

    /// Both start at the same speed, and stop softly.
    private static let pace = UnitCurve.bezier(startControlPoint: UnitPoint(x: 0.3, y: 0.55), endControlPoint: UnitPoint(x: 0.6, y: 1))
    private static let start = 0.3

    var body: some View {
        let u = space.unit, wide = space.size.width, part = seconds / slowest
        let length = max(u * 5, wide * 0.88 * part), duration = max(0.35, 1.1 * part)
        let (number, unit) = Say.span(seconds), gap = u * 1.6
        let unitRoom = Display.width(unit, size: space.text * 1.6, weight: .heavy, tracking: 0) + gap
        let title = Text(who).words(.heavy, 1.3), after = Text(unit).words(.heavy, 1.6).fixedSize()

        GeometryReader { box in
            let height = box.size.height, tail = min(u * 18, height * 0.45), radius = min(u * 17, height / 2, length)
            // The words stand on the bubble, or next to it when it is too short for them
            let beside = length + tail * 0.42 + u * 3
            let small = Digits(number, room: length - space.margin - u * 5 - unitRoom, height: height - u * 15)
            let large = Digits(number, room: wide - beside - space.margin - unitRoom, height: height - u * 15)
            let isOn = small.size.width >= min(large.size.width, u * 8.5), digits = isOn ? small : large
            let left = isOn ? space.margin : beside

            Reveal(after: Self.start, motion: .even(duration)) { run in
                let way = Self.pace.value(at: run), behind = (way - 1) * (length + tail)
                let words = VStack(alignment: .leading, spacing: u * 1.2) {
                    title
                    HStack(alignment: .lastTextBaseline, spacing: gap) {
                        digits.counted(way)
                        after
                    }
                }
                .padding(.leading, left)
                .frame(height: height)
                ZStack(alignment: .leading) {
                    paper
                    if isOn { words.foregroundStyle(ink) }
                }
                .mask(alignment: .leading) {
                    Bubble(side: .trailing, radius: radius, tail: tail, style: .hook)
                        .frame(width: length + radius)
                        .offset(x: behind - radius)
                }
                // The bubble pushes them in front of it, and is on the screen before they are
                if !isOn { words.offset(x: behind).opacity(max(0, 2 * way - 1)) }
            }
            if isFirst {
                let corner = isOn ? length : left + digits.width + unitRoom
                let first = Text("First!")
                    .words(.black, 1.6)
                    .frame(width: u * 26)
                    .padding(.vertical, u * 1.2)
                    .foregroundStyle(Palette.ink)
                    .background(Palette.sun, in: Bubble(side: .leading, radius: u * 6, tail: u * 6, style: .hook))
                Sway(seconds: 3.4, after: 2.2) { sway in first.rotationEffect(.degrees(7 + 2 * sway), anchor: .bottomLeading) }
                    .pops(after: Self.start + duration * 0.8, from: .bottomLeading)
                    .offset(x: min(corner - u * 7, wide - space.margin - u * 26), y: -u * 4)
            }
        }
    }
}

/// A number as tall as its place allows. Its digits may be narrow, but not wide.
private struct Digits {
    let number: String
    let size: CGSize
    let width: CGFloat

    init(_ number: String, room: CGFloat, height: CGFloat) {
        let count = number.reduce(0) { $0 + ($1 == "." ? 0.32 : 1) } - Self.blank(number)
        let wide = max(1, min(room / count, height / 1.6))
        self.number = number
        size = CGSize(width: wide, height: max(1, min(height, wide * 2.2)))
        width = wide * count
    }

    /// The empty space in front of the first digit, of which a 1 has a lot. Without it a number starts right under its title.
    private static func blank(_ number: String) -> CGFloat {
        Outline.digits[number.first?.wholeNumberValue ?? 0].boundingRect.minX
    }

    /// On its way up from 0. It keeps the place of the final number, so nothing around it moves.
    func counted(_ share: CGFloat) -> some View {
        let now = (Double(number) ?? 0) * share
        let text = number.contains(".") ? String(format: "%.1f", now) : "\(Int(now.rounded()))"
        return HStack(alignment: .bottom, spacing: 0) {
            ForEach(Array(text.enumerated()), id: \.offset) { _, character in
                if let value = character.wholeNumberValue {
                    Digit(value: value).frame(width: size.width, height: size.height)
                } else {
                    Circle().frame(width: size.width * 0.32, height: size.width * 0.32)
                }
            }
        }
        .padding(.leading, -Self.blank(text) * size.width)
        .frame(width: width, alignment: .leading)
    }
}
