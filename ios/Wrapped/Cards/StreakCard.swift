import SwiftUI

/// The longest run of days on which you two wrote to each other, as one unbroken line. It has a dot for every day, and the last
/// day is the face of that person.
struct StreakCard: StoryCard {
    static let look = CardLook(paper: Palette.sun, ink: Palette.ink, seconds: 8.5)
    let label: String

    private let days: Int
    private let name: String
    /// One line per row: "Since", "Sep 15,", "and still", "going."
    private let when: [String]
    private let isGoing: Bool
    private let face: Avatar
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let streak = story.streak, !streak.name.isEmpty, streak.days >= 2 else { return nil }
        (days, name) = (streak.days, streak.name)
        isGoing = streak.ongoing ?? false
        face = Avatar(story, name)
        switch (isGoing, streak.start, streak.end) {
        case (true, let start?, let end):
            let day = start.year == end?.year && story.mode != .all ? Say.monthDay(start) : Say.date(start)
            when = ["Since", day + ",", "and still", "going."]
        case (true, nil, _):
            when = ["And still", "going."]
        case (false, let start?, let end?):
            // A streak that ended may be with somebody from another time: months are enough
            let (first, last) = (Say.month(start), Say.month(end))
            when = first == last ? [first + "."] : [first, "to \(last)."]
        default:
            when = []
        }
        label = (["\(Say.int(days)) days in a row with \(name), both of you texting one-on-one every single day."] + when).joined(separator: " ")
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            title(room)
            Poster(who(room))
                .padding(.top, u * 5)
                .rises(2)
            Text(Say.whole("Both of you, one-on-one, every day."))
                .words()
                .padding(.top, u * 2.4)
                .rises(3)
            GeometryReader { box in
                trail(Snake(days: days, room: box.size, u: u))
            }
            .padding(.top, u * 5)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u * 2)
        .padding(.bottom, space.bottom + u * 2)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    // MARK: Words

    /// The words stand beside the number, three lines as tall as it is. A number with a comma has the whole width for itself.
    @ViewBuilder private func title(_ room: CGFloat) -> some View {
        let u = space.unit
        if days > 999 {
            count(Display.size(days, room: room, most: u * 40))
            // The comma keeps the two lines apart
            Poster("days in a row", size: Display.size("days in a row", room: room, most: u * 15))
                .padding(.top, u)
                .rises(1)
        } else {
            let lines = ["days", "in a", "row"]
            let wide = Display.ink([Say.int(days)], size: 100, digits: true).width + Display.ink(lines, size: 27.4).width
            let size = min((room - u * 3) * 100 / wide, space.v * 38)
            HStack(alignment: .lastTextBaseline, spacing: u * 3) {
                count(size)
                Poster(lines.joined(separator: "\n"), size: size * 0.274).rises(1)
            }
        }
    }

    private func count(_ size: CGFloat) -> some View {
        let width = Display.ink([Say.int(days)], size: size, digits: true).width
        return Poster(Say.int(days), size: size, digits: true)
            .hidden()
            .overlay(alignment: Alignment(horizontal: .leading, vertical: .lastTextBaseline)) {
                Drawn { part in
                    // From two days on: it never says "1 days"
                    Poster(Say.int(2 + Int(CGFloat(days - 2) * part)), size: size, digits: true)
                        // 40 is wider than 41. On the way it is squeezed a little, or it would run into the words
                        .visualEffect { number, box in number.scaleEffect(x: min(1, width / box.size.width), anchor: .leading) }
                }
            }
            .rises(0)
    }

    /// "with" and the name, broken where that lets them be largest.
    private func who(_ room: CGFloat) -> Display.Fitted {
        let u = space.unit, whole = "with \(name)"
        var best = Display.Fitted(lines: [whole], size: Display.size(whole, room: room, most: u * 20))
        for lines in 1...3 {
            var next = Display.fit(name, room: room, most: u * 13, lines: lines)
            if Display.width("with " + next.lines[0], size: next.size) <= room {
                next.lines[0] = "with " + next.lines[0]
            } else {
                next.lines.insert("with", at: 0)
            }
            next.size = min(next.size, space.v * 18 / CGFloat(next.lines.count))
            if next.size > best.size * 1.06 { best = next }
        }
        return best
    }

    // MARK: The line

    private func trail(_ snake: Snake) -> some View {
        let u = space.unit, beside = snake.end.x - snake.face / 2 - u * 3
        return ZStack(alignment: .bottomLeading) {
            if isGoing {
                Pulse()
                    .frame(width: snake.face, height: snake.face)
                    .pops(after: 1.55)
                    .position(snake.end)
            }
            Drawn { part in snake.stretch(from: 0, to: part) }
            // Holes in the line: on the paper they cannot be seen, so they come with it
            snake.dots.fill(Palette.sun)
            // The tip is solid. A hole opens when the line has closed around it
            Drawn { part in snake.stretch(from: part - snake.tip, to: part) }
            face.circle(snake.face - u * 2.4)
                .padding(u * 1.2)
                .background(Circle())
                .pops(after: 1.55)
                .position(snake.end)
            if let size = when.map({ Display.size($0, room: beside, most: min(u * 8, snake.face * 0.22)) }).min() {
                // Far enough apart for the comma after the day
                Poster(Display.Fitted(lines: when, size: size), leading: 1.03).rises(11)
            }
        }
    }
}

/// How much of the line there is. The number counts along with it: every dot is a day.
private struct Drawn<Content: View>: View {
    @ViewBuilder let content: (CGFloat) -> Content

    var body: some View {
        Reveal(after: 0.35, motion: .even(1.3)) { content(UnitCurve.easeOut.value(at: $0)) }
    }
}

/// Goes out from the face again and again: the streak is still going.
private struct Pulse: View {
    @Environment(\.cardTime) private var time

    var body: some View {
        let beat = time.isFinite ? max(0, time - 2.4).truncatingRemainder(dividingBy: 2) / 2 : 0
        let out = UnitCurve.easeOut.value(at: beat)
        Circle()
            .fill(Palette.coral)
            .scaleEffect(1 + 0.3 * out)
            .opacity(1 - out)
    }
}

/// The way of the line. It folds back and forth over the whole width, and its end hangs down to the face on the right.
private struct Snake {
    private(set) var line = Path(), dots = Path()
    /// How thick the line is, and what part of its length its tip is: a piece about as long as it is thick.
    let width: CGFloat, tip: CGFloat
    /// The size of the face, and its middle.
    let face: CGFloat, end: CGPoint

    init(days: Int, room: CGSize, u: CGFloat) {
        let count = days - 1
        face = max(u * 3, min(u * 38, room.height * 0.42))
        let free = max(1, room.height - face - u * 3)

        // A few long rows or many short ones: whatever makes the dots largest and leaves the fewest holes
        var (columns, rows, step, best) = (1, count, CGFloat(0), CGFloat(0))
        for c in 1...min(count, 90) {
            let r = (count + c - 1) / c
            let s = min(u * 20, room.width / (CGFloat(c) + 0.66), free / (CGFloat(r) - 0.34))
            let full = CGFloat(count) / CGFloat(r * c), tall = min(1, (1.6 * CGFloat(r - 1) + 0.66) * s / free)
            let score = s * full * full * tall.squareRoot()
            if score > best { (columns, rows, step, best) = (c, r, s, score) }
        }
        let pitch = rows > 1 ? min(step * 1.6, (free - step * 0.66) / CGFloat(rows - 1)) : step
        width = min(pitch * 0.66, step * 0.8, u * 13)
        let turn = min(pitch / 2, u * 10), dot = width * 0.5
        let right = room.width - turn - width / 2, left = rows > 1 ? turn + width / 2 : width / 2

        // Only the first row may be short, and the last one runs to the right
        for row in 0..<rows {
            let isForward = (rows - 1 - row) % 2 == 0, y = width / 2 + CGFloat(row) * pitch
            let (from, to) = isForward ? (left, right) : (right, left)
            for column in (row == 0 ? rows * columns - count : 0)..<columns {
                let x = from + (to - from) * CGFloat(column) / CGFloat(max(1, columns - 1))
                if line.isEmpty { line.move(to: CGPoint(x: x, y: y)) }
                dots.addEllipse(in: CGRect(x: x - dot / 2, y: y - dot / 2, width: dot, height: dot))
            }
            let side = to + (isForward ? turn : -turn), next = row < rows - 1 ? y + pitch : room.height - face / 2
            line.addArc(tangent1End: CGPoint(x: side, y: y), tangent2End: CGPoint(x: side, y: next), radius: turn)
            line.addArc(tangent1End: CGPoint(x: side, y: next), tangent2End: CGPoint(x: to, y: next), radius: turn)
        }
        end = CGPoint(x: right - face / 2 - u, y: room.height - face / 2)
        line.addLine(to: end)
        tip = 1.2 * width / (CGFloat(rows) * (right - left + turn * .pi) + end.y)
    }

    func stretch(from start: CGFloat, to end: CGFloat) -> some View {
        line.trimmedPath(from: max(0, start), to: end)
            .stroke(style: StrokeStyle(lineWidth: width * min(1, end / tip), lineCap: .round, lineJoin: .round))
    }
}
