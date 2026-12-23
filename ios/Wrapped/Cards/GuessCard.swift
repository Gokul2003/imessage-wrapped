import SwiftUI

/// Who is the number one? Up to four suspects: picture messages when there are photos, plain ones otherwise. The card waits
/// for a pick, says whether it was right, and moves on to the answer.
struct GuessCard: StoryCard {
    static let look = CardLook(paper: Palette.pink, ink: Palette.ink, seconds: 2.6, waits: true, isInteractive: true)
    let label = "Guess your number one"

    private let names: [String]
    /// Only when somebody has a photo. The others then show their initials.
    private let faces: [Avatar]?
    private let answer: String
    private let question: String
    @State private var pick: Pick?
    @Environment(\.space) private var space
    @Environment(StoryPlayer.self) private var player
    @Environment(TouchGate.self) private var touch

    init?(_ story: Story) { self.init(story, picked: nil) }

    /// With `picked` the card is drawn as if that name had been tapped three seconds after it appeared.
    init?(_ story: Story, picked: String?) {
        let options = story.guess?.options.filter { !$0.isEmpty } ?? []
        guard let answer = story.guess?.answer, options.count > 1, options.contains(answer), story.numberOne != nil else { return nil }
        self.answer = answer
        names = Array(options.prefix(4))
        faces = story.hasPhoto(names) ? names.map { Avatar(story, $0) } : nil
        question = "Your most one-on-one messages\n\(story.mode == .all ? "over the years" : "in \(story.periodLabel ?? "this year")") were with…"
        _pick = State(initialValue: picked.map { Pick(name: $0, isRight: $0 == answer, time: 3) })
    }

    var body: some View {
        let u = space.unit
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: u * 3.4) {
                ZStack(alignment: .topLeading) {
                    Title(small: "Who’s your", big: "#1?").modifier(Leaves(pick: pick))
                    if let pick { SincePick(pick) { Title(small: pick.isRight ? "Well well" : "Oof", big: pick.isRight ? "Yes!" : "Nope", tilt: pick.isRight ? 0 : -4) } }
                }
                ZStack(alignment: .topLeading) {
                    Text(Say.whole(question)).words(.bold).rises(3).modifier(Leaves(pick: pick))
                    if let pick { SincePick(pick) { Text(pick.line).words(.bold).rises(2) } }
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(pick?.spoken ?? "Who’s your number one? \(question)")
            .accessibilityAddTraits(.isHeader)
            suspects
                .padding(.vertical, u * 3.4)
            HStack(spacing: u * 2) {
                Sway(seconds: 1.4, after: 1.8) { Image(systemName: "hand.tap.fill").scaleEffect(1 + 0.12 * $0) }
                Text("Tap a \(faces == nil ? "name" : "face") to lock it in")
            }
            .words(.bold)
            .rises(8)
            .modifier(Leaves(pick: pick))
            .accessibilityHidden(true)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u * 2)
        .padding(.bottom, space.bottom)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .sensoryFeedback(trigger: pick) { _, now in now.map { $0.isRight ? .success : .error } }
    }

    private func choose(_ name: String, at time: Double) {
        // The touch may have become a hold or a swipe, and only the first pick counts
        guard !touch.isSpent, pick == nil else { return }
        let now = Pick(name: name, isRight: name == answer, time: time)
        pick = now
        player.answer(.init(name: name, isRight: now.isRight))
        var spoken = AttributedString(now.spoken)
        spoken.accessibilitySpeechAnnouncementPriority = .high
        AccessibilityNotification.Announcement(spoken).post()
    }

    // MARK: The suspects

    private var suspects: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin, gap = u * 3
        let free = space.size.height - space.top - space.bottom, plain = faces == nil
        let rows = CGFloat(plain ? names.count : (names.count + 1) / 2)
        let height = min(u * (plain ? 36 : 75), (free * (plain ? 0.48 : 0.57) - gap * (rows - 1)) / rows).rounded(.down)
        let half = ((room - gap) / 2).rounded(.down), caption = min(u * 13, height * 0.28).rounded()
        return ZStack(alignment: .topLeading) {
            ForEach(names.indices, id: \.self) { i in
                let isLeft = i % 2 == 0
                let title = plain ? fit(names[i], in: CGSize(width: room * 0.76, height: height * 0.72), most: height * 0.52)
                    : fit(names[i], in: CGSize(width: half - u * 7, height: caption * 0.72), most: caption * 0.44)
                Suspect(name: names[i], title: title, face: faces?[i], side: isLeft ? .leading : .trailing,
                        size: CGSize(width: half, height: height), caption: caption, pick: pick) { choose(names[i], at: $0) }
                    // Faces start larger: they bounce less, so neighbours do not touch
                    .enters(from: Pose(opacity: 0, width: plain ? 0.3 : 0.6, height: plain ? 0.3 : 0.6, anchor: isLeft ? .bottomLeading : .bottomTrailing),
                            after: 0.4 + 0.09 * Double(i), .land)
                    // The third of three faces stands in the middle
                    .frame(maxWidth: .infinity, alignment: !plain && names.count == 3 && i == 2 ? .center : isLeft ? .leading : .trailing)
                    .offset(y: CGFloat(plain ? i : i / 2) * (height + gap))
                    .zIndex(pick?.name == names[i] ? 1 : 0)
            }
        }
        .frame(height: height * rows + gap * (rows - 1), alignment: .top)
    }

    /// As large as the box allows, on up to three lines. It breaks only when that makes it a good deal larger.
    private func fit(_ name: String, in box: CGSize, most: CGFloat) -> Display.Fitted {
        let fits = (1...3).map { lines in
            var fitted = Display.fit(name, room: box.width, most: most, lines: lines)
            let ink = Display.ink(fitted.lines, size: fitted.size)
            fitted.size *= min(1, box.height / (ink.above + ink.below + 0.92 * fitted.size * CGFloat(fitted.lines.count - 1)))
            return fitted
        }
        func worth(_ fitted: Display.Fitted) -> CGFloat { fitted.size * [1.25, 1, 0.95][fitted.lines.count - 1] }
        return fits.max { worth($0) < worth($1) }!
    }
}

// MARK: - The pick

private struct Pick: Equatable {
    let name: String
    let isRight: Bool
    /// When, in seconds of the card.
    let time: Double

    var line: String { isRight ? "You know your own thumbs." : "Good guess, though. The answer’s next." }
    var spoken: String { (isRight ? "Yes! " : "Nope. ") + line }
    /// Seconds since then.
    func age(at now: Double) -> Double { now.isFinite ? now - time : .infinity }
}

/// Counts the seconds of its content from the pick on, or rather from when the question has left.
private struct SincePick<Content: View>: View {
    let pick: Pick
    let content: Content
    @Environment(\.cardTime) private var time

    init(_ pick: Pick, @ViewBuilder content: () -> Content) { (self.pick, self.content) = (pick, content()) }

    var body: some View { content.environment(\.cardTime, pick.age(at: time) - Leaves.seconds) }
}

/// Makes room for the verdict.
private struct Leaves: ViewModifier {
    static let seconds = 0.1
    let pick: Pick?
    @Environment(\.cardTime) private var time

    func body(content: Content) -> some View {
        content.opacity(1 - Motion.even(Self.seconds)(pick?.age(at: time) ?? 0))
    }
}

// MARK: - Pieces

/// A small line and a giant one, which takes all the height there is.
private struct Title: View {
    let small: String, big: String
    var tilt = 0.0
    @Environment(\.space) private var space

    var body: some View {
        let shape = Stretched(big), ink = Display.ink([big], size: 100)
        let size = (space.size.height - space.top - space.bottom) * 0.082
        VStack(alignment: .leading, spacing: size * 0.12) {
            // As if it always had a letter that reaches down, so that the giant word never changes its place
            Poster(small, size: size)
                .frame(height: size * 0.94, alignment: .top)
                .rises(0)
            GeometryReader { box in
                shape
                    .frame(width: min(box.size.width, box.size.height * 1.35 * ink.width / (ink.above + ink.below)))
                    .rotationEffect(.degrees(tilt))
                    .enters(from: Pose(opacity: 0, width: 0.7, height: 0.7, turn: -8, anchor: .bottomLeading), after: 0.1, .land)
            }
        }
    }
}

/// A message of somebody, to be tapped.
private struct Suspect: View {
    let name: String
    let title: Display.Fitted
    let face: Avatar?
    let side: Bubble.Side
    let size: CGSize
    let caption: CGFloat
    let pick: Pick?
    let choose: (Double) -> Void
    @Environment(\.space) private var space
    @Environment(\.cardTime) private var time

    var body: some View {
        let isPicked = pick?.name == name, isRight = pick?.isRight == true, since = pick?.age(at: time) ?? 0
        let turned = isPicked ? Motion.even(0.1)(since) : 0, shaken = isPicked && !isRight ? Motion.even(0.45)(since) : 1
        Button { choose(time) } label: {
            message(paper: Palette.ink.mix(with: isRight ? Palette.lime : Palette.coral, by: turned))
                .foregroundStyle(Palette.cream.mix(with: Palette.ink, by: turned))
                .contentShape(Rectangle())
        }
        .buttonStyle(Press(isOpen: pick == nil))
        // The picture covers a part of the bubble: they fade as one
        .compositingGroup()
        .opacity(isPicked ? 1 : 1 - 0.72 * Motion.even(0.25)(since))
        .background { if isPicked, isRight { Confetti(seconds: since, unit: space.unit, lean: side == .leading ? 0.35 : -0.35) } }
        // It starts where the finger left it
        .scaleEffect(isPicked ? 0.96 + (isRight ? 0.09 : 0.04) * Motion.land(since) : 1)
        .offset(x: space.unit * -3 * sin(4 * .pi * shaken) * (1 - shaken))
        .accessibilityLabel(name)
        .accessibilityAddTraits(isPicked ? .isSelected : [])
    }

    @ViewBuilder private func message(paper: Color) -> some View {
        let u = space.unit, radius = u * 6.2, tail = u * 4.6
        if let face {
            VStack(spacing: 0) {
                face.clipShape(UnevenRoundedRectangle(topLeadingRadius: radius, topTrailingRadius: radius, style: .circular))
                Poster(title)
                    .padding(.horizontal, u * 3.5)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .frame(height: caption)
            }
            .frame(width: size.width, height: size.height)
            .background(alignment: .bottom) {
                Bubble(side: side, radius: radius, tail: tail).fill(paper).frame(height: caption + radius)
            }
        } else {
            Poster(title)
                .padding(.horizontal, u * 6)
                .frame(minWidth: size.height * 1.25)
                .frame(height: size.height)
                .background { Bubble(side: side, radius: radius, tail: tail).fill(paper) }
        }
    }
}

private struct Press: ButtonStyle {
    let isOpen: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label.scaleEffect(isOpen && configuration.isPressed ? 0.96 : 1)
    }
}

/// Small messages in all colours. They burst out from behind the right answer and flutter down.
private struct Confetti: View {
    let seconds: Double
    let unit: CGFloat
    /// Towards the middle of the card, in radians.
    let lean: Double
    private static let colours = [Palette.lime, Palette.coral, Palette.sun, Palette.teal, Palette.cream, Palette.violet]

    var body: some View {
        if seconds < 2.2 {
            // The air slows them down, then they fall at an even speed
            let flown = (1 - exp(-3 * seconds)) / 3
            ForEach(0..<36, id: \.self) { i in
                let a = chance(i, 1), b = chance(i, 2), c = chance(i, 3)
                let angle = lean - .pi / 2 + 2.6 * (a - 0.5), speed = Double(unit) * (120 + 330 * b)
                let width = unit * (6 + 4 * c)
                Bubble(side: i % 2 == 0 ? .leading : .trailing, radius: width * 0.28, tail: width * 0.2)
                    .fill(Self.colours[i % 6])
                    .frame(width: width, height: width * 0.7)
                    .rotationEffect(.degrees((c - 0.5) * (60 + 260 * seconds)))
                    .scaleEffect(min(1, 0.3 + seconds * 5))
                    .offset(x: cos(angle) * speed * flown, y: sin(angle) * speed * flown + Double(unit) * 75 * (seconds - flown))
                    .opacity(min(1, (2.2 - seconds) / 0.5))
            }
        }
    }

    /// Between 0 and 1, and the same every time.
    private func chance(_ i: Int, _ kind: Int) -> Double {
        let x = sin(Double(i * 4 + kind) * 12.9898) * 43758.5453
        return x - x.rounded(.down)
    }
}
