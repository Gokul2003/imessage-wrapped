import SwiftUI

/// The last card: the whole story as one thread of messages, to look at, to share and to play again.
struct SummaryCard: StoryCard {
    static let look = CardLook(paper: Palette.ink, ink: Palette.cream, seconds: 30, isInteractive: true)
    let label: String

    private let sheet: SummarySheet
    private let picture: StoryPicture
    @Environment(\.space) private var space
    @Environment(StoryPlayer.self) private var player

    init?(_ story: Story) {
        guard let sheet = SummarySheet(story) else { return nil }
        self.sheet = sheet
        picture = StoryPicture(story: story, title: sheet.title)
        label = "Your \(story.period) recap"
    }

    var body: some View {
        VStack(spacing: space.v * 2) {
            sheet
            HStack(spacing: space.u * 2.4) {
                ShareLink(item: picture, preview: SharePreview(picture.title, image: picture)) {
                    face("Share", icon: "square.and.arrow.up")
                        .foregroundStyle(Palette.ink)
                        .background(Palette.lime, in: Capsule())
                }
                Button { player.go(to: 0) } label: {
                    face("Replay", icon: "arrow.counterclockwise")
                        .overlay { Capsule().strokeBorder(lineWidth: 2) }
                }
            }
            .buttonStyle(Gated())
            .padding(.horizontal, space.margin)
            // They only fade in: people aim at them
            .enters(from: Pose(opacity: 0), after: 1.2, .even(0.3))
        }
        .padding(.top, space.top)
        .padding(.bottom, space.bottom)
    }

    private func face(_ title: String, icon: String) -> some View {
        Label(title, systemImage: icon)
            .font(.system(size: space.text, weight: .heavy))
            .frame(maxWidth: .infinity)
            .frame(height: 50)
            .contentShape(Capsule())
    }
}

/// A button that does nothing when the touch has become a hold or a swipe. It is a style because a ShareLink has no action to
/// put the question in.
private struct Gated: PrimitiveButtonStyle {
    @Environment(TouchGate.self) private var touch

    func makeBody(configuration: Configuration) -> some View {
        Button { if !touch.isSpent { configuration.trigger() } } label: { configuration.label }
            .buttonStyle(.plain)
    }
}

/// What the card shows and what people share: the same thread, laid out for the space it is given.
struct SummarySheet: View {
    /// "2026 in iMessage"
    let title: String

    private enum Row { case heading, total, people, group(Story.Groups.Group), habits, persona(Story.Persona) }
    private let rows: [Row]
    private let story: Story
    private let people: [Story.Person]
    private let days: Int?
    private let emoji: Story.Emoji.Rank?
    private let hasPhoto: Bool, hasFaces: Bool
    @Environment(\.space) private var space

    init?(_ story: Story) {
        self.story = story
        title = "\(story.period) in iMessage".trimmingCharacters(in: .whitespaces)
        people = Array(story.topPeople.filter { !$0.name.isEmpty && $0.total > 0 }.prefix(5))
        days = story.streak.flatMap { $0.name.isEmpty || $0.days < 2 ? nil : $0.days }
        emoji = story.emoji?.top.first
        let group = story.groups?.top?.first { !$0.name.isEmpty && $0.total > 0 }
        hasPhoto = people.first.map { story.hasPhoto($0.name) } ?? false
        hasFaces = story.hasPhoto(people.map(\.name)) || group?.photo != nil
        var rows = [Row.heading]
        if (story.total ?? 0) > 0 { rows.append(.total) }
        if !people.isEmpty { rows.append(.people) }
        guard rows.count > 1 else { return nil }
        if let group { rows.append(.group(group)) }
        if days != nil || emoji != nil { rows.append(.habits) }
        if let persona = story.persona, !persona.title.isEmpty { rows.append(.persona(persona)) }
        self.rows = rows
    }

    var body: some View {
        GeometryReader { box in
            // Every part has a height in units. The unit is as large as all parts together allow, but never so large that a line
            // gets too long; what is left then makes the parts taller, and what is in them grows
            let room = box.size.height, isTall = room > space.u * 150, most = space.u * 0.95
            let gaps = gap * CGFloat(rows.count - 1)
            let u = min(most, room / rows.reduce(gaps) { $0 + height($1, most, isTall) })
            let heights = rows.map { height($0, u, isTall) }, v = room / heights.reduce(gaps, +)
            VStack(alignment: .leading, spacing: gap * v) {
                ForEach(rows.indices, id: \.self) { i in
                    part(rows[i], u, heights[i] * v, v / u, 0.12 + 0.14 * Double(i - 1))
                        .frame(height: heights[i] * v)
                }
            }
        }
        .padding(.horizontal, space.margin)
        .accessibilityElement()
        .accessibilityLabel(rows.map(sentence).joined(separator: ". ") + ".")
    }

    private let gap: CGFloat = 1.9
    private var width: CGFloat { space.size.width - 2 * space.margin }

    /// In units. The number and the names take what they need, up to a limit.
    private func height(_ row: Row, _ u: CGFloat, _ isTall: Bool) -> CGFloat {
        switch row {
        case .heading: return 5.6
        case .total: return aroundTotal + height(of: number(u, u * 16)) / u
        case .people:
            let head = hasPhoto ? (isTall ? 30 : 26) : 9 + height(of: fit(people[0].name, peopleWidth(u), u * (isTall ? 22 : 17))) / u
            return 7 + head + (people.count > 1 ? 2.4 + CGFloat(people.count - 1) * line : 0)
        case .group(let group): return 13 + max(7, height(of: name(of: group, u, u * 11)) / u)
        case .habits: return 21.5
        case .persona: return isTall ? 28 : 24
        }
    }

    @ViewBuilder private func part(_ row: Row, _ u: CGFloat, _ h: CGFloat, _ stretch: CGFloat, _ delay: Double) -> some View {
        switch row {
        case .heading: heading(u, h)
        case .total: total(u, h, delay)
        case .people: ranking(u, h, stretch, delay)
        case .group(let group): top(group, u, h, delay)
        case .habits: habits(u, h, delay)
        case .persona(let persona): type(persona, u, h, delay)
        }
    }

    /// The same for VoiceOver.
    private func sentence(_ row: Row) -> String {
        switch row {
        case .heading: return [title, story.span].compactMap(\.self).joined(separator: ", ")
        case .total:
            let all = Say.count(story.total ?? 0, "message")
            if hasBoth { return "\(all), \(Say.int(direct)) one-on-one and \(Say.int(grouped)) in groups" }
            return grouped > 0 ? "\(all) in group chats" : Say.count(story.total ?? 0, "one-on-one message")
        case .people:
            let others = people.dropFirst().map { "\($0.name) with \(Say.int($0.total))" }.joined(separator: ", ")
            return "Your number one is \(people[0].name), with \(Say.count(people[0].total, "one-on-one message"))" + (others.isEmpty ? "" : ". Then \(others)")
        case .group(let group): return "Your top group is \(group.name), with \(Say.count(group.total, "message"))"
        case .habits:
            let used = emoji.map { "Your top emoji is \($0.e)" + ($0.n > 0 ? ", \(Say.count($0.n, emojiUnit))" : "") }
            return [used, days.map { "\(Say.int($0)) days \(inARow)" }].compactMap(\.self).joined(separator: ". ")
        case .persona(let persona): return "You are \(persona.title)"
        }
    }

    // MARK: Parts

    private func heading(_ u: CGFloat, _ h: CGFloat) -> some View {
        // The dates of a whole history say which years, and leave no room to say it twice
        let title = story.span != nil && story.mode == .all ? "iMessage" : title
        return HStack(alignment: .firstTextBaseline, spacing: 0) {
            Poster(fit(title, width - (story.span.map { Small.width($0, u) + u * 4 } ?? 0), h, lines: 1))
            Spacer(minLength: 0)
            if let span = story.span { Small(span, u) }
        }
        .rises()
    }

    private func total(_ u: CGFloat, _ h: CGFloat, _ delay: Double) -> some View {
        let messages = Say.plural(story.total ?? 0, "message")
        return bubble(.trailing, Palette.lime, u, h, delay) {
            VStack(alignment: .leading, spacing: u * (hasBoth ? 1.8 : 2.4)) {
                HStack(alignment: .firstTextBaseline, spacing: u * 2.4) {
                    Poster(number(u, h - u * aroundTotal))
                    if hasBoth { Poster(messages, size: u * 6) }
                }
                if hasBoth {
                    Small("\(Say.int(direct)) one-on-one    \(Say.int(grouped)) in groups", u, room: width - u * 10)
                } else {
                    Poster(grouped > 0 ? "in group chats" : Say.whole("one-on-one \(messages)"), size: u * 6)
                }
            }
            .frame(width: width - u * 10, alignment: .leading)
        }
    }

    private var direct: Int { story.direct?.total ?? 0 }
    private var grouped: Int { story.groups?.total ?? 0 }
    private var hasBoth: Bool { direct > 0 && grouped > 0 }
    /// The padding, and the line below the number.
    private var aroundTotal: CGFloat { hasBoth ? 12.5 : 14.8 }

    private func number(_ u: CGFloat, _ h: CGFloat) -> Display.Fitted {
        let beside = hasBoth ? u * 2.4 + Display.width("messages", size: u * 6) : 0
        return fit(Say.int(story.total ?? 0), width - u * 10 - beside, h, lines: 1)
    }

    private func peopleWidth(_ u: CGFloat) -> CGFloat { width - space.u * 6 - u * 10 }
    /// One of the people from number two on.
    private var line: CGFloat { hasFaces ? 7.2 : 6.4 }

    private func ranking(_ u: CGFloat, _ h: CGFloat, _ stretch: CGFloat, _ delay: Double) -> some View {
        let inside = peopleWidth(u), first = people[0]
        let step = u * line * min(1.3, max(1, stretch))
        let head = h - u * 7 - (people.count > 1 ? CGFloat(people.count - 1) * step + u * 2.4 : 0)
        // A very long name gets some of the room of the picture
        var face = hasPhoto ? min(head, u * 34) : 0
        var name = fit(first.name, inside - (hasPhoto ? face + u * 3 : 0), head - u * (hasPhoto ? 13 : 9))
        for smaller in [u * 22, u * 14] where hasPhoto && name.size < u * 5.4 {
            (face, name) = (smaller, fit(first.name, inside - smaller - u * 3, head - u * 13))
        }
        return bubble(.leading, Palette.coral, u, h, delay) {
            VStack(alignment: .leading, spacing: u * 2.4) {
                HStack(spacing: 0) {
                    VStack(alignment: .leading, spacing: u * (hasPhoto ? 2.2 : 2.8)) {
                        HStack(spacing: 0) {
                            Small("#1 one-on-one", u)
                            if !hasPhoto {
                                Spacer(minLength: 0)
                                Small(Say.int(first.total), u)
                            }
                        }
                        Poster(name)
                        if hasPhoto { Small(Say.count(first.total, "message"), u) }
                    }
                    if hasPhoto {
                        Spacer(minLength: 0)
                        Avatar(story, first.name)
                            .frame(width: face, height: face)
                            .clipShape(RoundedRectangle(cornerRadius: u * 5, style: .continuous))
                    }
                }
                .frame(height: head)
                if people.count > 1 {
                    VStack(spacing: 0) {
                        ForEach(people.indices.dropFirst(), id: \.self) { i in
                            person(i, u, inside)
                                .frame(height: step)
                                .enters(from: Pose(opacity: 0, y: u * 3), after: delay + 0.1 + 0.07 * Double(i))
                        }
                    }
                }
            }
            .frame(width: inside)
        }
    }

    private func person(_ i: Int, _ u: CGFloat, _ room: CGFloat) -> some View {
        let person = people[i], count = Say.int(person.total)
        return HStack(alignment: .firstTextBaseline, spacing: 0) {
            Small("\(i + 1)", u).frame(width: u * 5, alignment: .leading)
            Group {
                if hasFaces {
                    Avatar(story, person.name).circle(u * 6.4).padding(.trailing, u * 2.1)
                } else {
                    Color.clear.frame(width: 0, height: u * 6.4)
                }
            }
            // Half the height of a capital above the line
            .alignmentGuide(.firstTextBaseline) { $0[VerticalAlignment.center] + u * 1.6 }
            Poster(fit(person.name, room - u * (hasFaces ? 16.5 : 8) - Small.width(count, u, digits: true), u * 6.6, most: u * 4.9, lines: 2))
                .alignmentGuide(.firstTextBaseline) { ($0[.firstTextBaseline] + $0[.lastTextBaseline]) / 2 }
            Spacer(minLength: 0)
            Small(count, u, digits: true)
        }
    }

    private func top(_ group: Story.Groups.Group, _ u: CGFloat, _ h: CGFloat, _ delay: Double) -> some View {
        bubble(.trailing, Palette.teal, u, h, delay) {
            HStack(spacing: u * 3) {
                if hasFaces { Avatar(story, group: group.name, photo: group.photo).circle(u * 13) }
                VStack(alignment: .leading, spacing: u * 1.9) {
                    HStack(spacing: 0) {
                        Small("Top group", u)
                        Spacer(minLength: 0)
                        Small(Say.int(group.total), u)
                    }
                    Poster(name(of: group, u, h - u * 13))
                }
            }
            .frame(width: width - space.u * 9 - u * 10)
        }
        .frame(maxWidth: .infinity, alignment: .trailing)
    }

    private func name(of group: Story.Groups.Group, _ u: CGFloat, _ h: CGFloat) -> Display.Fitted {
        fit(group.name, width - space.u * 9 - u * (hasFaces ? 26 : 10), h, most: u * 10, lines: 2)
    }

    private func habits(_ u: CGFloat, _ h: CGFloat, _ delay: Double) -> some View {
        let streak = days.map { fit("\(Say.int($0)) days", u * 43, h - u * 12.5, lines: 1) }
        let bubbleWidth = streak.map { max(Small.width(inARow, u), Display.width($0.text, size: $0.size)) + u * 12 } ?? 0
        return HStack(spacing: 0) {
            if let emoji {
                let unit = Say.plural(emoji.n, emojiUnit)
                let count = fit(Say.int(emoji.n), u * 17, u * 6.4, lines: 1)
                let countWidth = emoji.n > 0 ? max(Small.width(unit, u), Display.width(count.text, size: count.size)) + u * 2 : 0
                HStack(spacing: u * 2) {
                    Text(emoji.e)
                        .font(.system(size: Display.size(emoji.e, room: width - bubbleWidth - countWidth, most: min(h * 0.86, u * 24), tracking: 0)))
                        .fixedSize()
                    if emoji.n > 0 {
                        VStack(alignment: .leading, spacing: u * 1.6) {
                            Poster(count)
                            Small(unit, u)
                        }
                    }
                }
                .enters(from: Pose(opacity: 0, width: 0.6, height: 0.6, anchor: .leading), after: delay, .land)
            }
            Spacer(minLength: 0)
            if let streak {
                bubble(.trailing, Palette.sun, u, h, delay + 0.08) {
                    VStack(alignment: .leading, spacing: u * 1.6) {
                        Poster(streak)
                        Small(inARow, u)
                    }
                }
            }
        }
    }

    private var emojiUnit: String { story.emoji?.unit == "texts" ? "text" : "time" }
    /// This card gets shared, so it only says who it was when that is number one. A longer line would take the room of the emoji.
    private var inARow: String { story.streak?.name == people.first?.name ? "in a row with your #1" : "in a row, one person" }

    private func type(_ persona: Story.Persona, _ u: CGFloat, _ h: CGFloat, _ delay: Double) -> some View {
        let inside = width - u * 10, figure = u * 34
        return bubble(.leading, Palette.pink, u, h, delay) {
            HStack(spacing: 0) {
                VStack(alignment: .leading, spacing: u * 1.9) {
                    Small("You are", u)
                    Poster(fit(persona.title, inside - figure - u * 3, h - u * 12.4, most: u * 12))
                }
                Spacer(minLength: 0)
                Mascot(persona.id).frame(width: figure, height: h - u * 4.4)
            }
            .frame(width: inside)
        }
    }

    // MARK: Pieces

    private func bubble(_ side: Bubble.Side, _ colour: Color, _ u: CGFloat, _ h: CGFloat, _ delay: Double, @ViewBuilder content: () -> some View) -> some View {
        content()
            .padding(.horizontal, u * 5)
            .frame(height: h)
            .foregroundStyle(Palette.ink)
            .background(colour, in: Bubble(side: side, radius: u * 7, tail: u * 4))
            .enters(from: Pose(opacity: 0, width: 0.8, height: 0.8, anchor: side == .leading ? .bottomLeading : .bottomTrailing), after: delay, .land)
    }

    /// The largest type at which `text` fills a place of this width and height. One more line has to be worth it.
    private func fit(_ text: String, _ width: CGFloat, _ height: CGFloat, most: CGFloat = .infinity, lines: Int = 3) -> Display.Fitted {
        var best: Display.Fitted?
        for count in 1...lines {
            // Broken as if there were no limit, so that the lines come out about equally long
            var fitted = Display.fit(text, room: width, most: .infinity, lines: count)
            let limit = min(most, fitted.size * height / self.height(of: fitted)), isWide = fitted.size < limit
            fitted.size = min(fitted.size, limit)
            if fitted.size * 0.94 > best?.size ?? 0 { best = fitted }
            // More lines only help against the width
            if !isWide { break }
        }
        return best!
    }

    private func height(of type: Display.Fitted) -> CGFloat {
        let ink = Display.ink(type.lines, size: type.size)
        return ink.above + ink.below + type.leading * type.size * CGFloat(type.lines.count - 1)
    }
}

/// One line of small text. Only the letters count, not the empty space of a line around them.
private struct Small: View {
    let text: String
    let size: CGFloat
    let digits: Bool

    init(_ text: String, _ u: CGFloat, room: CGFloat = .infinity, digits: Bool = false) {
        self.text = text
        self.digits = digits
        size = Display.size(text, room: room, most: u * 4.6, weight: .bold, tracking: 0)
    }

    static func width(_ text: String, _ u: CGFloat, digits: Bool = false) -> CGFloat {
        Display.width(text, size: u * 4.6, weight: .bold, tracking: 0, digits: digits)
    }

    var body: some View {
        Text(Say.whole(text))
            .font(digits ? .system(size: size, weight: .bold).monospacedDigit() : .system(size: size, weight: .bold))
            .fixedSize()
            .frame(height: size * 0.94)
    }
}

private extension Story {
    /// "2026", or "2019–2026".
    var period: String { periodLabel ?? year.map(String.init) ?? "" }
}
