import SwiftUI

/// The day with the most messages: a page torn off a calendar, as tall as the phone allows, with the count stuck on it. Below
/// it, what made that day so big.
struct BusiestCard: StoryCard {
    static let look = CardLook(paper: Palette.ink, ink: Palette.cream, seconds: 8)
    let label: String

    private let story: Story
    private let day: Story.BusiestDay
    /// "6.3", when it was well above an average day.
    private let times: String?
    /// The biggest conversation of that day: "297 in", "Lake House".
    private let chat: (share: String, name: String)?
    private let mix: String?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let day = story.busiestDay, day.count > 0 else { return nil }
        (self.story, self.day) = (story, day)
        let date = day.date, most = day.topCount ?? 0, direct = day.directCount ?? 0, grouped = day.groupCount ?? 0
        times = day.timesAverage.flatMap { $0 >= 20 ? Say.int($0) : $0 >= 1.5 ? Say.tenth($0) : nil }
        if let name = day.topName, !name.isEmpty, most > 0 {
            chat = ("\(most >= day.count ? "All" : Say.int(most)) \(day.topKind == "group" ? "in" : "with")", name)
        } else {
            chat = nil
        }
        mix = direct > 0 && grouped > 0 ? "\(Say.int(direct)) one-on-one, \(Say.int(grouped)) in groups." : nil
        var label = "Your biggest day was \(Say.weekday(date)), \(Say.months[date.month - 1]) \(date.day), \(date.year), with \(Say.count(day.count, "message"))"
        if let times { label += ". That is \(times) times your average day" }
        if let chat { label += ". \(chat.share) \(chat.name)" }
        if let mix { label += ". \(mix)" }
        self.label = label
    }

    /// A short phone keeps its height for the page.
    private var isShort: Bool { !space.isTall }
    private var small: CGFloat { space.unit * (isShort ? 0.8 : 1) }

    var body: some View {
        let u = space.unit, room = space.size.width - 2 * space.margin
        VStack(alignment: .leading, spacing: 0) {
            Poster("Your biggest day", size: Display.size("Your biggest day", room: room, most: u * 14))
                .rises(0)
            calendar
                .padding(.top, u * 5)
                .padding(.bottom, small * 6 + u * 4)
            facts(room)
        }
        .padding(.horizontal, space.margin)
        .padding(.top, space.top + u)
        .padding(.bottom, space.bottom + u)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    // MARK: Calendar

    private var calendar: some View {
        let u = space.unit, sticker = Sticker(count: day.count, unit: small, text: space.text)
        // The sticker hangs over the corner of the page
        let over = CGSize(width: u * 2, height: small * 6 + u * 2.5)
        let page = Page(date: day.date, width: space.u * 80, taken: CGSize(width: sticker.box.width - over.width, height: sticker.box.height - over.height))
        return Sway(seconds: 6, after: 2.2) { swing in
            ZStack {
                Hanging(after: 0.25) { Torn().fill(Palette.pink).scaleEffect(x: -1).rotationEffect(.degrees(3)) }
                Hanging(after: 0.4) { page.rotationEffect(.degrees(-4)) }
                Color.clear
                    .overlay(alignment: .bottomTrailing) {
                        Reveal(after: 1, motion: .land) { there in
                            sticker
                                .rotationEffect(.degrees(9))
                                // Half the usual bounce, or it would reach the words on the page
                                .scaleEffect(max(0.001, min(there, (1 + there) / 2)), anchor: .bottomTrailing)
                                .opacity(there > 0 ? 1 : 0)
                        }
                        .offset(over)
                    }
                    .rotationEffect(.degrees(-4))
            }
            .rotationEffect(.degrees(0.5 * swing), anchor: .top)
        }
        .frame(width: space.u * 80)
        .frame(maxWidth: .infinity)
    }

    // MARK: Facts

    private func facts(_ room: CGFloat) -> some View {
        let u = small, face = u * 16, average = "your average day"
        return VStack(alignment: .leading, spacing: u * 4) {
            if let times {
                let left = room - u * 3 - Display.width(average, size: space.text * 1.15, weight: .heavy, tracking: 0)
                HStack(alignment: .firstTextBaseline, spacing: u * 2.5) {
                    Poster(times + "×", size: Display.size(times + "×", room: left, most: u * 17)).foregroundStyle(Palette.coral)
                    Text(average).words(.heavy, 1.15)
                }
                .rises(9)
            }
            if let chat {
                let names = [2, 3].map { Display.fit(chat.name, room: room - face - u * 3.6, most: u * 10, lines: $0) }
                HStack(spacing: u * 3.6) {
                    (day.topKind == "group" ? Avatar(story, group: chat.name, photo: day.topPhoto) : Avatar(story, chat.name)).circle(face)
                    VStack(alignment: .leading, spacing: u * 1.6) {
                        Text(chat.share).words(.bold)
                        Poster(isShort && names[0].size > space.text ? names[0] : names[1])
                    }
                }
                .rises(10)
            }
            if let mix {
                Text(Say.whole(mix)).words(.bold).rises(11)
            }
        }
    }
}

/// A sheet that is held at its top edge: it falls open and swings to rest.
private struct Hanging<Sheet: View>: View {
    let after: Double
    @ViewBuilder let sheet: Sheet
    @Environment(\.cardTime) private var time

    var body: some View {
        let open = Motion.land(time, after: after)
        sheet
            .rotation3DEffect(.degrees(-89 * (1 - open)), axis: (1, 0, 0), anchor: .top, perspective: 0.5)
            .opacity(open > 0 ? 1 : 0)
    }
}

/// Month and year on top, the day as tall as the page has room for, the weekday below.
private struct Page: View {
    let date: Day
    let width: CGFloat
    /// The corner at the bottom that the sticker covers.
    let taken: CGSize
    @Environment(\.space) private var space

    var body: some View {
        let u = space.unit, edge = u * 5, weekday = Say.weekday(date), day = "\(date.day)", ink = Display.ink([day], size: 100)
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                word(Say.months[date.month - 1], u * 7.6)
                Spacer()
                word("\(date.year)", u * 7.6)
            }
            .padding(.horizontal, edge)
            .padding(.bottom, u)
            .frame(height: u * 16, alignment: .bottom)
            .background(Palette.coral)
            GeometryReader { box in
                // Set taller than the font has it, never wider
                Stretched(day)
                    .frame(width: min(box.size.width, box.size.height * ink.width / (ink.above + ink.below)), height: box.size.height)
                    .frame(maxWidth: .infinity)
            }
            .padding(.horizontal, u * 7)
            .padding(.top, u * 5)
            word(weekday, Display.size(weekday, room: width - edge - taken.width - u * 3.5, most: u * 7.6, weight: .heavy, tracking: -0.02))
                .padding([.leading, .bottom], edge)
                .frame(height: taken.height + u * 3, alignment: .bottom)
        }
        .foregroundStyle(Palette.ink)
        .background(Palette.cream)
        .clipShape(Torn())
    }

    /// Not as tight as a poster: at this size the letters would touch.
    private func word(_ text: String, _ size: CGFloat) -> some View {
        Text(text).tracking(-0.02 * size).words(.heavy, size / space.text)
    }
}

/// How many messages, in a bubble.
private struct Sticker: View {
    let count: Int
    let unit: CGFloat
    /// Known beforehand, because the page keeps this corner free.
    let box: CGSize
    private let size: CGFloat

    init(count: Int, unit: CGFloat, text: CGFloat) {
        (self.count, self.unit) = (count, unit)
        size = Display.size(count, room: unit * 37, most: unit * 18)
        let number = Display.ink([Say.int(count)], size: size, digits: true)
        let word = Display.width(Say.plural(count, "message"), size: text * 1.1, weight: .heavy, tracking: 0)
        box = CGSize(width: max(number.width, word) + unit * 12, height: number.above + text * 1.32 + unit * 10)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: unit * 2) {
            CountUp(value: count, size: size, after: 1)
            Text(Say.plural(count, "message")).words(.heavy, 1.1)
        }
        .padding(.leading, unit * 6)
        .frame(width: box.width, height: box.height, alignment: .leading)
        .foregroundStyle(Palette.ink)
        .background(Palette.sun, in: Bubble(side: .trailing, radius: unit * 8, tail: unit * 9, style: .hook))
    }
}

/// A sheet with a ragged top, where it was torn off its pad.
private struct Torn: Shape {
    /// How deep the tear goes from tooth to tooth, in percent of the width.
    private static let edge: [CGFloat] = [2.8, 0.9, 3.2, 1, 3.8, 0.1, 2.3, 1.4, 2.9, 0.4, 4.8, 0.8, 4.4, 0.8, 3.9, 0.3, 3.9, 1.4, 3.6, 1.2, 4, 0.1, 4.2, 1, 3, 0, 4.4]

    func path(in rect: CGRect) -> Path {
        let step = rect.width / CGFloat(Self.edge.count - 1)
        return Path { path in
            path.addLines(Self.edge.enumerated().map { CGPoint(x: rect.minX + step * CGFloat($0), y: rect.minY + rect.width * $1 / 100) })
            path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
            path.addLine(to: CGPoint(x: rect.minX, y: rect.maxY))
            path.closeSubpath()
        }
    }
}
