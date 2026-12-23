import SwiftUI

/// Your texting type: a character on a turning star, its name as large as the phone allows, and the numbers that made it so.
struct PersonaCard: StoryCard {
    static let look = CardLook(paper: Palette.lime, ink: Palette.ink, seconds: 8.5)
    let label: String

    private let id: String?
    /// "You’re the" and "Rapid Replier".
    private let lead: String, title: String
    private let line: String?
    private let evidence: [String]
    private let scope: String?
    @Environment(\.space) private var space

    init?(_ story: Story) {
        guard let persona = story.persona else { return nil }
        let name = persona.title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty else { return nil }
        id = persona.id
        let article = name.count > 4 && name.lowercased().hasPrefix("the ")
        lead = article ? "You’re the" : "You’re"
        title = article ? String(name.dropFirst(4)) : name
        line = persona.line.flatMap { $0.isEmpty ? nil : $0 }
        evidence = Array((persona.evidence ?? []).filter { !$0.isEmpty }.prefix(3))
        scope = persona.scope.flatMap { $0.isEmpty ? nil : "Based on \($0)." }
        let told = ["Your texting type: \(name)", line] + evidence + [scope]
        label = told.compactMap(\.self).map { ".?!".contains($0.last!) ? $0 : $0 + "." }.joined(separator: " ")
    }

    var body: some View {
        // A short phone shows less, or the character would have no room
        let isTall = space.isTall, u = space.unit, room = space.size.width - 2 * space.margin
        let name = Display.fit(title, room: room, most: u * (isTall ? 24 : 20))
        VStack(alignment: .leading, spacing: 0) {
            art
                .padding(.horizontal, -space.margin)
                .padding(.bottom, u * 3)
            Poster(lead, size: u * 8.4)
                .rises(4)
            Poster(name)
                .padding(.top, u * 2.6)
                .rises(4.6)
            if let line {
                // As far from the letters whether or not one of them reaches below the line
                even(line, scale: 1.1, room: room)
                    .padding(.top, max(u * 2.6, u * 6 - Display.ink(name.lines, size: name.size).below))
                    .rises(6.5)
            }
            proof(isTall ? evidence : Array(evidence.prefix(2)), room: room)
            if let scope {
                Text(Say.whole(scope).replacingOccurrences(of: ", ", with: ",\n"))
                    .words()
                    .padding(.top, u * 3.8)
                    .rises(10.5)
            }
        }
        .padding(.horizontal, space.margin)
        .padding(.bottom, space.bottom)
    }

    /// Messages in a row, so only the last one has a tail.
    private func proof(_ lines: [String], room: CGFloat) -> some View {
        let u = space.unit, side = u * 3.8, radius = u * 4.7
        let plain = AnyShape(RoundedRectangle(cornerRadius: radius))
        let last = AnyShape(Bubble(side: .leading, radius: radius, tail: u * 4.4, style: .hook))
        return VStack(alignment: .leading, spacing: u * 1.6) {
            ForEach(lines.indices, id: \.self) { i in
                even(lines[i], room: room - 2 * side)
                    .foregroundStyle(Palette.lime)
                    .padding(.horizontal, side)
                    .padding(.vertical, u * 1.6)
                    .background(Palette.ink, in: i < lines.count - 1 ? plain : last)
                    .pops(after: 1.1 + 0.12 * Double(i), from: .bottomLeading)
            }
        }
        .padding(.top, lines.isEmpty ? 0 : u * 3.8)
    }

    /// Running text in lines of about the same length: no word is left alone on the last one.
    private func even(_ text: String, scale: CGFloat = 1, room: CGFloat) -> some View {
        func width(_ text: String) -> CGFloat { Display.width(text, size: space.text * scale, weight: .bold, tracking: 0) }
        let words = text.split(separator: " ").map { width(String($0)) }, gap = width(" ")
        func lines(_ room: CGFloat) -> Int {
            var count = 1, used = -gap
            for word in words {
                if used > 0, used + gap + word > room - 1 { (count, used) = (count + 1, -gap) }
                used += gap + word
            }
            return count
        }
        let fewest = lines(room)
        let narrowest = stride(from: room / 3, to: room, by: 3).first { lines($0) == fewest }
        return Text(Say.whole(text)).words(.bold, scale).frame(maxWidth: fewest > 1 ? narrowest : nil, alignment: .leading)
    }

    // MARK: The character

    /// Everything above the words, up to the edge of the screen. The star may run behind the header, the character may not.
    private var art: some View {
        GeometryReader { box in
            let (w, h) = (box.size.width, box.size.height)
            let star = max(1, min(w * 0.98, h - space.u * 2))
            let top = space.top + space.u * 2, bottom = h - star * 0.12
            Burst(size: star)
                .position(x: w / 2, y: min((top + bottom) / 2, h - star / 2))
            Mascot(id)
                .enters(from: .small(from: .bottom), after: 0.2, .land)
                .frame(width: w - 2 * space.margin, height: max(1, bottom - top))
                .position(x: w / 2, y: (top + bottom) / 2)
        }
    }
}

/// The star opens with a twist, and then turns once in a minute.
private struct Burst: View {
    let size: CGFloat
    @Environment(\.cardTime) private var time

    var body: some View {
        Path.star(CGPoint(x: size / 2, y: size / 2), size / 2, size * 0.41, points: 22)
            .fill(Palette.pink)
            .frame(width: size, height: size)
            .rotationEffect(.degrees(time.isFinite ? time * 6 : 0))
            .enters(from: Pose(width: 0, height: 0, turn: -70), .settle(0.8))
    }
}
