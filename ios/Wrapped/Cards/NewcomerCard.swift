import SwiftUI

/// Somebody who hardly wrote last year, and who writes all the time now. They are typing in a small bubble, which opens until
/// it runs off the card: their picture, and under it how much the two of you write. Without a picture they go on typing, and
/// the number is as tall as the phone allows.
struct NewcomerCard: StoryCard {
    static let look = CardLook(paper: Palette.coral, ink: Palette.ink, seconds: 8)
    let label: String

    /// "Zero texts in 2025. Then came"
    private let kicker: String
    private let name: String
    /// "12" and "messages in 2025". When there were none, the kicker says so already.
    private let before: (count: String, words: String)?
    private let figure: Int
    private let unit: String
    /// "3,790 so far.", or which days are compared.
    private let note: String?
    private let face: Avatar?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let new = story.newcomer, !new.name.isEmpty, new.now > max(0, new.before) else { return nil }
        let last = new.beforeLabel ?? "before", this = new.nowLabel ?? "now"
        name = new.name
        // Someone who was around in a group last year had a voice there: then it has to say what the zero is about
        let alone = (new.beforeInGroups ?? 0) > 0 ? " one-on-one" : ""
        kicker = (new.before == 0 ? "Zero\(alone) texts" : "Quiet\(alone)") + " in \(last). Then came"
        before = new.before == 0 ? nil : (Say.int(new.before), "\(Say.plural(new.before, "message")) in \(last)")
        if let (pace, since) = story.newcomerPace {
            // Usually this is also the number one, whose total was shown a moment ago: give the pace instead
            figure = Int(pace.rounded(.toNearestOrEven))
            unit = "messages a day between you two,\nsince your first on \(Say.monthDay(since))."
            note = new.name == story.numberOne?.name ? nil : "\(Say.int(new.now)) so far."
        } else {
            figure = new.now
            let goesOn = story.lastDate.map { "\($0.year)" == this && ($0.month, $0.day) != (12, 31) } ?? false
            unit = "one-on-one messages in \(this)" + (goesOn && new.comparableNote == nil ? " so far" : "")
            note = new.comparableNote.map { "Counting \($0)" }
        }
        face = story.hasPhoto(new.name) ? Avatar(story, new.name) : nil
        let now = "\(Say.int(figure)) \(unit.replacing("\n", with: " "))"
        label = "\(kicker) \(name): " + [before.map { "from \($0.count) \($0.words) to \(now)" } ?? now, note]
            .compactMap { $0 }.map { $0.hasSuffix(".") ? $0 : $0 + "." }.joined(separator: " ")
    }

    var body: some View {
        let u = space.unit
        VStack(alignment: .leading, spacing: 0) {
            Text(Say.whole(kicker).replacing("Then came", with: "Then\u{A0}came"))
                .words(.heavy, 1.25)
                .rises(0)
            Poster(title)
                .padding(.top, u * 3)
                .rises(1)
            if let before {
                HStack(spacing: u * 3) {
                    Poster(before.count, size: u * 7, digits: true)
                        .foregroundStyle(Palette.cream)
                        .padding(.horizontal, u * 4)
                        .padding(.vertical, u * 3)
                        .background { Bubble(side: .leading, radius: u * 5, tail: u * 5, style: .hook) }
                        .pops(after: 0.35, from: .bottomLeading)
                    Text(before.words).words(.heavy, 1.2).rises(3)
                }
                .padding(.leading, u * 3)
                .padding(.top, u * 5)
            }
            Message(face: face, u: u) { caption }
                .padding(.top, u * 6)
                .padding(.leading, u * 3)
        }
        .padding(.leading, space.margin)
        .padding(.top, space.top)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// Above a picture the name stands on one line, if it does not get small there.
    private var title: Display.Fitted {
        let u = space.unit, room = space.size.width - 2 * space.margin
        let first = Display.fit(name, room: room, most: u * (before == nil ? 30 : 22), lines: face == nil ? 2 : 1)
        return face == nil || first.size >= u * 13 ? first : Display.fit(name, room: room, most: u * (before == nil ? 22 : 15))
    }

    private var caption: some View {
        let u = space.unit, room = space.size.width - space.margin - u * 3 - u * 12
        return VStack(alignment: .leading, spacing: 0) {
            if face == nil {
                TallNumber(value: figure, after: 1.35).rises(9.6)
            } else {
                CountUp(value: figure, size: Display.size(figure, room: room, most: min(u * 46, space.v * 20)), after: 1.35).rises(9.6)
            }
            Text(Say.whole(unit))
                .words(.bold)
                .foregroundStyle(Palette.cream)
                .padding(.top, u * 4)
                .rises(10.6)
            if let note {
                Text(note)
                    .words(.medium)
                    .foregroundStyle(Palette.cream)
                    .padding(.top, u)
                    .rises(11.2)
            }
        }
        .foregroundStyle(Palette.lime)
        .padding(.horizontal, u * 6)
        .padding(.top, u * (face == nil ? 1 : 5.5))
        .padding(.bottom, space.bottom + u * 2)
    }
}

/// Somebody is typing. Then the bubble opens to the right and downwards, until only its first corner is left on the card.
private struct Message<Caption: View>: View {
    let face: Avatar?
    let u: CGFloat
    @ViewBuilder let caption: Caption
    @Environment(\.cardTime) private var time

    var body: some View {
        let open = CGFloat(Motion.settle(0.8)(time, after: 0.95))
        VStack(alignment: .leading, spacing: 0) {
            if let face {
                GeometryReader { box in
                    let size = typing.towards(CGSize(width: box.size.width + past.width, height: box.size.height), open)
                    Sway(seconds: 10, after: 2.4) { sway in
                        face.frame(width: size.width, height: size.height)
                            .scaleEffect(1.03 + 0.03 * sway)
                            .frame(width: size.width, height: size.height)
                            .clipped()
                    }
                    .opacity(min(1, open * 1.8))
                }
            } else {
                Color.clear.frame(height: dots.height)
            }
            caption
        }
        .mask { bubble(open) }
        .background(alignment: .topLeading) {
            ZStack(alignment: .topLeading) {
                bubble(open)
                let part = face == nil ? open : 0, place = typing.towards(dots, part)
                Dots(size: u * (3.4 + 9.6 * part), lift: 0.45 - 0.2 * part)
                    .frame(width: place.width, height: place.height)
                    .opacity(face == nil ? 1 : max(0, 1 - open * 3))
            }
            .foregroundStyle(Palette.ink)
            .pops(after: 0.45, from: .topLeading)
        }
    }

    private var typing: CGSize { CGSize(width: u * 27, height: u * 18) }
    /// The room of the dots when they stay, and grow to 13. They stand on the margin of the number.
    private var dots: CGSize { CGSize(width: u * 65.3, height: u * 33) }
    /// How far the open bubble reaches past the edges of the card. Below, its tail has to be gone.
    private var past: CGSize { CGSize(width: u * 2, height: u * 24) }

    private func bubble(_ open: CGFloat) -> some View {
        GeometryReader { box in
            let size = typing.towards(CGSize(width: box.size.width + past.width, height: box.size.height + past.height), open)
            Bubble(side: .leading, radius: u * (8 + 10 * open), tail: u * 6, style: .hook)
                .overlay(alignment: .trailing) {
                    // The corners on this side are gone when they get to the edge of the card
                    RoundedRectangle(cornerRadius: u * 8 * min(1, 3 * (1 - open))).frame(width: size.width / 2)
                }
                .frame(width: size.width, height: size.height)
        }
    }
}

/// Typing dots that calm down as they grow.
private struct Dots: View {
    let size: CGFloat
    /// How high they jump, in parts of their size.
    let lift: CGFloat
    @Environment(\.cardTime) private var time

    var body: some View {
        HStack(spacing: size * 0.55) {
            ForEach(0..<3) { i in
                let wave = time.isFinite ? max(0, sin(2 * .pi * (time / 1.2 - Double(i) * 0.14))) : 0
                Circle()
                    .fill(Palette.coral)
                    .frame(width: size, height: size)
                    .offset(y: -size * lift * wave)
                    .opacity(1 - lift * wave)
            }
        }
    }
}

/// A number that runs up, with digits as tall as their place allows. Its first and last digit touch the sides.
private struct TallNumber: View {
    let value: Int
    let after: Double
    @Environment(\.cardTime) private var time

    var body: some View {
        let now = Int((Double(value) * min(1, Motion.settle(1.1)(time, after: after))).rounded())
        GeometryReader { box in
            let all = Array(Say.int(value)), digits = Array(Say.int(now))
            // A comma takes a third of a digit
            let width = box.size.width / (all.reduce(0) { $0 + ($1 == "," ? 0.34 : 1) } - ink(all[0]).minX - 1 + ink(all[all.count - 1]).maxX)
            let hang = value > 999 ? width * 0.2 : 0
            HStack(alignment: .bottom, spacing: 0) {
                ForEach(digits.indices, id: \.self) { i in
                    if let digit = digits[i].wholeNumberValue {
                        Digit(value: digit).frame(width: width, height: min(box.size.height - hang, width * 3.5))
                    } else {
                        Stretched(",")
                            .frame(width: width * 0.24, height: width * 0.44)
                            .frame(width: width * 0.34)
                            .offset(y: hang)
                    }
                }
            }
            .offset(x: -width * ink(digits[0]).minX)
            .frame(maxHeight: .infinity, alignment: .bottom)
            .padding(.bottom, hang)
        }
    }

    /// Where the digit is in its space, which goes from 0 to 1.
    private func ink(_ digit: Character) -> CGRect { Outline.digits[digit.wholeNumberValue ?? 0].boundingRect }
}

private extension CGSize {
    /// A size on the way from this one to `other`.
    func towards(_ other: CGSize, _ part: CGFloat) -> CGSize {
        CGSize(width: width + (other.width - width) * part, height: height + (other.height - height) * part)
    }
}

extension Story {
    /// Messages a day with the newcomer since the very first one. Only for someone who really is new, and at a good pace.
    var newcomerPace: (perDay: Double, since: Day)? {
        guard let new = newcomer, new.before == 0, let since = new.firstDate, let pace = new.perDay, pace >= 10 else { return nil }
        return (pace, since)
    }
}
