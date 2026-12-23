import SwiftUI

/// The title is one sentence, "Your 2026 in iMessage", and the year is two messages in it. When the card opens, somebody is
/// still typing the second one. A tap anywhere starts the story, so the round sign is only a sign.
struct IntroCard: StoryCard {
    static let look = CardLook(paper: Palette.cobalt, ink: Palette.cream, seconds: 7, waits: true)
    let label: String

    /// "20" and "26", or "2012–" and "2026" for a whole history.
    private let first: String, second: String
    private let when: String?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let title = (story.periodLabel ?? story.year.map(String.init))?.trimmingCharacters(in: .whitespaces), !title.isEmpty else { return nil }
        let years = title.split { "-–".contains($0) }.map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        if years.count == 2 {
            // The thin space keeps the dash off the digit
            (first, second) = (years[0] + "\u{2009}–", years[1])
        } else if title.count == 4, title.allSatisfy(\.isNumber) {
            (first, second) = (String(title.prefix(2)), String(title.suffix(2)))
        } else {
            (first, second) = ("All", title)
        }
        let start = years.count == 2 ? story.firstDate.map(Say.month) : nil
        let span = start.map { "Since \($0)" } ?? story.span
        // When it needs two lines, they break between the dates and not inside one
        when = span?.replacing(" ", with: "\u{A0}").replacing("to\u{A0}", with: "to ")
        let spoken = start.map { ", since \($0)" } ?? story.span.map { ", \($0)" } ?? ""
        label = "Your \(years.count == 2 ? years.joined(separator: " to ") : title) in iMessage\(spoken). Tap to start."
    }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            Poster("Your", size: u * 26)
                .rises(0)
            Year(first: first, second: second)
                .padding(.top, u * 3.4)
                .padding(.bottom, u * 4.6)
            Poster("in iMessage", size: Display.size("in iMessage", room: room, most: u * 22))
                .rises(10)
            HStack(spacing: 0) {
                if let when { Text(when).words().rises(11) }
                Spacer(minLength: u * 3)
                HStack(spacing: u * 3) {
                    Text("Tap to start").words(.heavy, 1.15).fixedSize()
                    GoSign().frame(width: u * 13, height: u * 13)
                }
                .rises(12)
            }
            .padding(.top, u * 3.4)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u * 2)
        .padding(.bottom, space.bottom)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background { shapes }
    }

    /// Two bubbles in the paper, so large that they are only shapes. The upper one ends in the gap below "Your".
    private var shapes: some View {
        let u = space.u, line = space.top + space.unit * 22, colour = Color(hex: 0x2340E0)
        return ZStack {
            Bubble(side: .leading, radius: u * 30, tail: u * 20)
                .fill(colour)
                .frame(width: u * 120, height: u * 62)
                .enters(from: Pose(x: u * 30), .settle(1.6))
                .position(x: u * 90, y: line - u * 31)
            Bubble(side: .trailing, radius: u * 34, tail: u * 22)
                .fill(colour)
                .frame(width: u * 110, height: u * 70)
                .enters(from: Pose(x: u * -30), .settle(1.6))
                .position(x: u * 3, y: space.size.height * 1.07 - u * 35)
        }
    }
}

/// The two halves of the year. They share the height there is, and their digits are set taller to fill it.
private struct Year: View {
    let first: String, second: String
    @Environment(\.space) private var space

    var body: some View {
        let digits = (Stretched(first), Stretched(second))
        // Both in the same type: the longer half is the wider bubble
        let inks = [first, second].map { Display.ink([$0], size: 100) }, widest = max(inks[0].width, inks[1].width)
        GeometryReader { box in
            let height = (box.size.height - space.unit * 2.6) / 2
            let edge = CGSize(width: height * 0.17, height: height * 0.155)
            // Never wider than the font has them, that would look squashed
            let scale = min((space.u * 86 - 2 * edge.width) / widest, (height - 2 * edge.height) / inks[0].above)
            let widths = inks.map { $0.width * scale + 2 * edge.width }
            let radius = height * 0.27, tail = min(space.margin * 0.94, height * 0.17)
            digits.0.fill(Palette.ink)
                .padding(.horizontal, edge.width)
                .padding(.vertical, edge.height)
                .background { Bubble(side: .leading, radius: radius, tail: tail).fill(Palette.cream) }
                .frame(width: widths[0], height: height)
                .enters(from: .small(from: .bottomLeading), after: 0.18, .settle(0.7))
            Reveal(after: 1.2, motion: .settle(0.7)) { sent in
                let part = CGSize(width: 0.56 + 0.44 * sent, height: 0.54 + 0.46 * sent)
                Bubble(side: .trailing, radius: radius, tail: tail)
                    .fill(Palette.lime)
                    .overlay {
                        digits.1.fill(Palette.ink)
                            .padding(.horizontal, edge.width * part.width)
                            .padding(.vertical, edge.height * part.height)
                            .opacity(min(1, sent * 2.5))
                    }
                    .frame(width: widths[1] * part.width, height: height * part.height)
                    .frame(width: widths[1], height: height, alignment: .bottomTrailing)
            }
            .overlay(alignment: .bottomTrailing) {
                Reveal(after: 1.08, motion: .even(0.12)) { gone in
                    TypingDots(size: height * 0.12)
                        .opacity(1 - gone)
                        .frame(width: widths[1] * 0.56, height: height * 0.54)
                }
            }
            .pops(after: 0.6, from: .bottomTrailing)
            .overlay(alignment: .topLeading) {
                // In the middle of the round corner
                let size = min(space.unit * 13, height * 0.25), middle = radius * 0.293 - size / 2
                Tapback(size: size).offset(x: middle, y: middle).pops(after: 1.8)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomTrailing)
        }
        .foregroundStyle(Palette.ink)
    }
}

/// "!!", stuck to the corner of a message.
private struct Tapback: View {
    let size: CGFloat

    var body: some View {
        Circle()
            .fill(Palette.coral)
            .padding(size * 0.08)
            .background(Palette.cobalt, in: Circle())
            .overlay { Poster("!!", size: size * 0.6) }
            .frame(width: size, height: size)
    }
}

/// Go on. Once the card is still, a ring leaves it every 1.8 seconds.
private struct GoSign: View {
    @Environment(\.cardTime) private var time

    var body: some View {
        let beat = time.isFinite && time > 2.4 ? ((time - 2.4) / 1.8).truncatingRemainder(dividingBy: 1) : 0
        GeometryReader { box in
            let size = box.size.width
            Circle()
                .strokeBorder(Palette.lime, lineWidth: size * 0.06)
                .scaleEffect(1.5 - 0.5 * (1 - beat) * (1 - beat))
                .opacity(1 - beat)
            Circle().fill(Palette.lime)
            Image(systemName: "chevron.right")
                .font(.system(size: size * 0.46, weight: .heavy))
                .foregroundStyle(Palette.ink)
                .offset(x: size * (0.02 + 0.08 * sin(.pi * min(1, beat / 0.6))))
                .frame(width: size, height: size)
        }
    }
}
