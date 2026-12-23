import SwiftUI

/// The group chats, each with a picture as large as its share of the messages. Below them, who wrote the most.
struct GroupsCard: StoryCard {
    static let look = CardLook(paper: Palette.cobalt, ink: Palette.cream, seconds: 9)
    let label: String

    private let story: Story
    private let count: Int
    /// "7,040 messages. You sent 19%."
    private let summary: String
    private let top: [Story.Groups.Group]
    private let talker: Story.Groups.Talker?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let groups = story.groups, groups.total > 0, groups.count > 0 else { return nil }
        self.story = story
        count = groups.count
        let ranked = (groups.top ?? []).filter { !$0.name.allSatisfy(\.isWhitespace) && $0.total > 0 }.sorted { $0.total > $1.total }.prefix(5)
        // A group too small to see is left out, not blown up
        top = ranked.filter { Double($0.total) >= Double(ranked[0].total) * 0.06 }
        talker = groups.topTalker.flatMap { $0.name.isEmpty || $0.count <= 0 ? nil : $0 }
        let yours = groups.sent.map { $0 > 0 ? " You sent \(Say.roundPercent(Double($0) / Double(groups.total)))." : " You just read along." } ?? ""
        summary = Say.count(groups.total, "message") + "." + yours

        var label = "\(Say.count(count, "group chat")) with \(summary)"
        if !top.isEmpty { label += " The biggest is" }
        for group in top {
            label += " \(Self.title(group)): \(Say.count(group.total, "message"))"
            if let members = group.members, members > 0 { label += ", you and \(Say.count(members, "other"))" }
            label += "."
        }
        if let talker {
            label += " You heard most from \(talker.name): \(Say.count(talker.count, "message"))"
            if let chats = talker.chats, chats > 1 { label += " in \(Say.int(chats)) groups" }
            label += "."
        }
        self.label = label
    }

    /// An unnamed group is called after its people. "+ 4 more" can go: the size stands right below.
    private static func title(_ group: Story.Groups.Group) -> String {
        let name = group.name.trimmingCharacters(in: .whitespacesAndNewlines)
        return group.named == false ? name.replacing(#/ \+ \d+ more$/#, with: "") : name
    }

    private var room: CGFloat { space.size.width - 2 * space.margin }

    var body: some View {
        let u = space.unit
        VStack(alignment: .leading, spacing: 0) {
            headline
            Text(summary)
                .words(.bold)
                .padding(.top, u * 2)
                .rises(2)
            GeometryReader { box in list(box.size.height) }
                .padding(.vertical, u * 4.5)
            if let talker { bubble(talker) }
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, space.bottom + u)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    /// On two lines, or on one where many groups need the height of a short phone.
    private var headline: some View {
        let number = Say.int(count), chats = Say.plural(count, "group chat"), isFlat = !space.isTall && top.count > 3
        let lines = isFlat ? ["Your \(number) \(chats)"] : ["Your \(number)", chats]
        let size = lines.map { Display.size($0, room: room * 0.98, most: space.unit * 17) }.min()!, gap = size * 0.18
        let layout = isFlat ? AnyLayout(HStackLayout(alignment: .top, spacing: size * 0.22)) : AnyLayout(VStackLayout(alignment: .leading, spacing: gap))
        return layout {
            HStack(alignment: .top, spacing: gap) {
                Poster("Your", size: size)
                Poster(number, size: size)
                    .foregroundStyle(Palette.lime)
                    .pops(after: 0.2, from: .bottom)
            }
            // The comma of "1,204" must not push the next line down
            .frame(height: size * 0.72, alignment: .top)
            .rises(0)
            Poster(chats, size: size).rises(1)
        }
    }

    // MARK: Groups

    @ViewBuilder private func list(_ high: CGFloat) -> some View {
        let u = space.unit, side = u * 3.6
        if top.count == 1 {
            VStack(alignment: .leading, spacing: u * 5) {
                Avatar(story, group: top[0].name, photo: top[0].photo)
                    .aspectRatio(1, contentMode: .fit)
                    .clipShape(Circle())
                    .pops(after: 0.45)
                entry(0, CGSize(width: room, height: high * 0.4), most: u * 17)
            }
            .frame(maxHeight: .infinity)
        } else if top.count > 1 {
            let (whole, rows, gap) = measure(high)
            VStack(alignment: .leading, spacing: gap) {
                ForEach(top.indices, id: \.self) { i in
                    let size = whole * part(i), picture = Avatar(story, group: top[i].name, photo: top[i].photo).circle(size)
                    HStack(spacing: side) {
                        // Once they are all there they float a little, one after the other
                        Sway(seconds: 4, after: 2.2 + 0.35 * Double(i)) { picture.offset(y: size * 0.03 * $0) }
                            .pops(after: 0.45 + 0.12 * Double(i))
                            .frame(width: whole)
                        entry(i, CGSize(width: room - whole - side, height: rows[i]), most: max(size * 0.5, space.text * 1.4))
                    }
                    .frame(height: rows[i])
                }
            }
            .frame(maxHeight: .infinity)
        }
    }

    private func entry(_ i: Int, _ room: CGSize, most: CGFloat) -> some View {
        let group = top[i], members = group.members ?? 0
        return Entry(name: Self.title(group), number: i == 0 ? Say.count(group.total, "message") : Say.int(group.total),
                     people: members > 0 ? "you\u{A0}+\u{A0}\(Say.int(members))" : nil, room: room, most: most)
            .enters(from: Pose(opacity: 0, x: -20), after: 0.55 + 0.12 * Double(i))
    }

    /// The area of a picture is the group's share of the messages, so its width is the root of that.
    private func part(_ i: Int) -> CGFloat { CGFloat(Double(top[i].total) / Double(top[0].total)).squareRoot() }

    /// How large the largest picture can be, and the rows that come out of it. None of them is lower than its words.
    private func measure(_ high: CGFloat) -> (whole: CGFloat, rows: [CGFloat], gap: CGFloat) {
        let least = space.unit * 2.4, gaps = CGFloat(top.count - 1)
        func rows(_ whole: CGFloat) -> [CGFloat] { top.indices.map { max(whole * part($0), space.text * 2.9) } }
        var whole = space.unit * CGFloat(56 - 4 * top.count)
        while whole > space.text, rows(whole).reduce(least * gaps, +) > high { whole -= 1 }
        let spare = rows(whole).reduce(high, -)
        return (whole, rows(whole), min(space.unit * 6, max(least, spare / (gaps + 2))))
    }

    // MARK: Who wrote the most

    private func bubble(_ talker: Story.Groups.Talker) -> some View {
        let u = space.unit, face = u * 16, gap = u * 4.2, edge = u * 4.6, wide = room - face - gap - 2 * edge
        let flat = Display.size(talker.name, room: wide, most: u * 11)
        let told = Say.count(talker.count, "message"), chats = talker.chats ?? 0
        let words = VStack(alignment: .leading, spacing: u * 1.8) {
            Text("You heard most from").words(.bold)
            Poster(flat > u * 6 ? Display.Fitted(lines: [talker.name], size: flat) : Display.fit(talker.name, room: wide, most: u * 8, lines: 3))
            ViewThatFits(in: .horizontal) {
                Text(chats > 1 ? "\(told), \(Say.int(chats)) groups" : told).words(.bold)
                Text(chats > 1 ? "\(told)\nin \(Say.int(chats)) groups" : told).words(.bold)
            }
        }
        return HStack(alignment: .bottom, spacing: gap) {
            Avatar(story, talker.name)
                .circle(face)
                .pops(after: 1.35)
            Reveal(after: 1.5, motion: .land) { there in
                words
                    .padding(.horizontal, edge)
                    .padding(.vertical, u * 3.4)
                    .foregroundStyle(Palette.ink)
                    .background(Palette.pink, in: Bubble(side: .leading, radius: u * 6, tail: u * 7, style: .hook))
                    // Half the usual bounce, or it would reach the edge of the screen
                    .scaleEffect(max(0.001, min(there, (1 + there) / 2)), anchor: .bottomLeading)
                    .opacity(there > 0 ? 1 : 0)
            }
        }
    }
}

/// The name of a group, on as many lines as make it largest, and its numbers.
private struct Entry: View {
    let name: String
    let number: String
    /// "you + 5"
    let people: String?
    let room: CGSize
    let most: CGFloat
    @Environment(\.space) private var space

    var body: some View {
        let text = space.text, gap = people == nil ? "" : "\u{2002} "
        // The numbers stand on one line, a little smaller if need be, or else on two
        let flat = size(number + gap + (people ?? "")), isSplit = people != nil && flat < text * 0.82
        let title = fit(room.height - text * (isSplit ? 3.1 : 1.9))
        // Down to the last baseline: whether a name has a "y" in it must not move the numbers
        let high = Display.ink(title.lines, size: title.size).above + title.size * 0.92 * CGFloat(title.lines.count - 1)
        VStack(alignment: .leading, spacing: text * 0.6) {
            Poster(title).frame(height: high, alignment: .top)
            Text("\(Text(number).fontWeight(.heavy).foregroundStyle(Palette.lime))\(isSplit ? "\n" : gap)\(people ?? "")")
                .words(.semibold, (isSplit ? size(number) : flat) / text)
        }
    }

    private func size(_ numbers: String) -> CGFloat {
        Display.size(numbers, room: room.width, most: space.text, weight: .heavy, tracking: 0)
    }

    private func fit(_ high: CGFloat) -> Display.Fitted {
        func score(_ title: Display.Fitted) -> CGFloat { title.size * (1.06 - 0.06 * CGFloat(title.lines.count)) }
        return (1...4).map { lines in
            // The best place to break first and only then the size: the height leaves more than one choice
            var title = Display.fit(name, room: room.width, most: 200, lines: lines)
            title.size = min(title.size, most, high / (0.92 * CGFloat(title.lines.count) - 0.2))
            return title
        }.max { score($0) < score($1) }!
    }
}
