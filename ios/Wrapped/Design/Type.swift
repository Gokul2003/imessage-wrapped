import SwiftUI
#if canImport(UIKit)
import UIKit
typealias SystemFont = UIFont
#else
import AppKit
/// Tools/render_cards.sh draws the cards on a Mac.
typealias SystemFont = NSFont
#endif

/// The display face: the system font at its heaviest, set tight. Sizes come from measuring, so a name is always as large as
/// its place allows, whatever its length or script.
enum Display {
    /// In em. The same for every size, so that measuring at one size is enough.
    static let tracking: CGFloat = -0.045

    static func font(_ size: CGFloat, _ weight: SystemFont.Weight = .black, digits: Bool = false) -> SystemFont {
        digits ? .monospacedDigitSystemFont(ofSize: size, weight: weight) : .systemFont(ofSize: size, weight: weight)
    }

    /// The width of one line.
    static func width(_ text: String, size: CGFloat, weight: SystemFont.Weight = .black, tracking: CGFloat = tracking, digits: Bool = false) -> CGFloat {
        guard !text.isEmpty, size > 0 else { return 0 }
        let look: [NSAttributedString.Key: Any] = [.font: font(size, weight, digits: digits), .tracking: tracking * size]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: look))
        return CTLineGetTypographicBounds(line, nil, nil, nil)
    }

    /// The size at which `text` fills `room` on one line, no larger than `most`.
    static func size(_ text: String, room: CGFloat, most: CGFloat, weight: SystemFont.Weight = .black, tracking: CGFloat = tracking, digits: Bool = false) -> CGFloat {
        guard room > 0, most > 0 else { return max(1, min(room, most)) }
        // The system font changes its proportions with the size, so the first guess is checked once at the real one
        var size = min(most, 100 * room / max(1, width(text, size: 100, weight: weight, tracking: tracking, digits: digits)))
        let real = width(text, size: size, weight: weight, tracking: tracking, digits: digits)
        if real > room { size *= room / real }
        return max(1, (size * 10).rounded(.down) / 10)
    }

    /// The same for a number that counts up: every digit takes the same width.
    static func size(_ number: Int, room: CGFloat, most: CGFloat) -> CGFloat {
        size(Say.int(number), room: room, most: most, digits: true)
    }

    /// A name broken into at most `lines` lines, so that it can be set as large as possible.
    static func fit(_ name: String, room: CGFloat, most: CGFloat, lines most_: Int = 2) -> Fitted {
        var words = tokens(name)
        // With very many words the shortest neighbours stay together: seven pieces are enough to choose from
        while words.count > 7 {
            let i = (0..<words.count - 1).min { words[$0].text.count + words[$0 + 1].text.count < words[$1].text.count + words[$1 + 1].text.count }!
            words[i] = (words[i].text + words[i].gap + words[i + 1].text, words[i + 1].gap)
            words.remove(at: i + 1)
        }
        guard words.count > 1, most_ > 1 else {
            return Fitted(lines: [name], size: size(name, room: room, most: most))
        }
        var best: (score: CGFloat, fitted: Fitted)?
        // Every way to cut between the words
        for cuts in 0..<(1 << (words.count - 1)) where cuts.nonzeroBitCount < most_ {
            var lines: [String] = [], line = ""
            for (i, word) in words.enumerated() {
                line += word.text
                if i == words.count - 1 || cuts >> i & 1 == 1 {
                    lines.append(line)
                    line = ""
                } else {
                    line += word.gap
                }
            }
            let size = lines.map { self.size($0, room: room, most: most) }.min() ?? 1
            // Where `most` is the limit, many breaks give the same size: then the lines should be about equally long
            let longest = lines.map { width($0, size: 100) }.max() ?? 0
            var score = size * (1 - 0.06 * CGFloat(lines.count - 1)) - longest * 0.0002
            // "Jr" or "III" alone on a line looks like a mistake
            if lines.count > 1, lines.last!.count < 4 { score *= 0.75 }
            if best == nil || score > best!.score { best = (score, Fitted(lines: lines, size: size)) }
        }
        return best!.fitted
    }

    /// A name as large as a box of this width and height allows, on up to three lines.
    static func fill(_ name: String, width: CGFloat, height: CGFloat, most: CGFloat = .infinity) -> Fitted {
        (1...3).map { count in
            // First where to break it, as if there were no other limit: then its lines are about equally long
            var fitted = fit(name, room: width, most: 1000, lines: count)
            fitted.size = min(fitted.size, most, height / fitted.height)
            return fitted
        }
        .max { $0.worth < $1.worth }!
    }

    struct Fitted: Equatable {
        var lines: [String]
        var size: CGFloat
        var text: String { lines.joined(separator: "\n") }

        /// From line to line, in parts of the size. Capitals with an accent need more than others, or they touch the line above.
        var leading: CGFloat { max(0.92, (lines.dropFirst().map { Display.ink([$0], size: 100).above }.max() ?? 0) / 100 + 0.05) }

        /// All lines together, in parts of the size. Most names get the same room, with letters like "g" and "y" or without.
        var height: CGFloat {
            let ink = Display.ink(lines, size: 100)
            return max(0.92, (ink.above + ink.below) / 100) + leading * CGFloat(lines.count - 1)
        }

        /// One more line has to pay off.
        fileprivate var worth: CGFloat { size * (1 - 0.06 * CGFloat(lines.count)) }
    }

    /// Words, each with what follows it. A long double-barrelled name may break at its hyphen, and an emoji stays with the
    /// word before it.
    private static func tokens(_ name: String) -> [(text: String, gap: String)] {
        var out: [(text: String, gap: String)] = []
        for word in name.split(whereSeparator: \.isWhitespace).map(String.init) {
            if word.count > 9, let hyphen = word.dropFirst().dropLast().firstIndex(of: "-") {
                out.append((String(word[...hyphen]), ""))
                out.append((String(word[word.index(after: hyphen)...]), " "))
            } else if !out.isEmpty, !word.contains(where: { $0.isLetter || $0.isNumber }) {
                out[out.count - 1].text += " " + word
            } else {
                out.append((word, " "))
            }
        }
        return out
    }
}

/// Large, heavy, tight type. For fixed poster layouts: its size does not follow Dynamic Type, it fills the space it is given.
///
/// Its frame is the ink and nothing else: from the top of the capitals to the lowest point of the last line, and from the
/// left edge of the first letter. So big and small type line up on one margin, and a gap is exactly as large as it says.
struct Poster: View {
    let lines: [String]
    let size: CGFloat
    /// From one baseline to the next, in parts of the size.
    var leading: CGFloat
    var digits: Bool
    var alignment: TextAlignment

    init(_ text: String, size: CGFloat, leading: CGFloat = 0.92, digits: Bool = false, alignment: TextAlignment = .leading) {
        self.init(Display.Fitted(lines: text.components(separatedBy: "\n"), size: size), leading: leading, digits: digits, alignment: alignment)
    }

    init(_ fitted: Display.Fitted, leading: CGFloat? = nil, digits: Bool = false, alignment: TextAlignment = .leading) {
        (lines, size, self.leading, self.digits, self.alignment) = (fitted.lines, fitted.size, leading ?? fitted.leading, digits, alignment)
    }

    var body: some View {
        let ink = Display.ink(lines, size: size, digits: digits)
        InkBox(ink: ink, height: ink.above + ink.below + CGFloat(lines.count - 1) * size * leading, isCentred: alignment == .center) {
            Text(lines.joined(separator: "\n"))
                .font(digits ? .system(size: size, weight: .black).monospacedDigit() : .system(size: size, weight: .black))
                .tracking(Display.tracking * size)
                .lineHeight(.multiple(factor: leading))
                .multilineTextAlignment(alignment)
                .fixedSize()
        }
    }
}

/// Holds one text and is as large as its ink. Outside it has the edges and baselines of the ink, whatever the text itself says.
private struct InkBox: Layout {
    let ink: Display.Ink
    let height: CGFloat
    let isCentred: Bool

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        CGSize(width: ink.width, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let text = subviews[0].dimensions(in: .unspecified)
        subviews[0].place(at: CGPoint(x: isCentred ? bounds.midX - text.width / 2 : bounds.minX - ink.left,
                                      y: bounds.minY + ink.above - text[.firstTextBaseline]), proposal: .unspecified)
    }

    func explicitAlignment(of guide: VerticalAlignment, in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGFloat? {
        switch guide {
        case .firstTextBaseline: ink.above
        case .lastTextBaseline: height - ink.below
        default: nil
        }
    }

    func explicitAlignment(of guide: HorizontalAlignment, in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGFloat? { nil }
}

extension Display {
    struct Ink {
        /// Empty space in front of the first letter.
        var left: CGFloat = 0
        var width: CGFloat = 0
        /// Above the first baseline and below the last one.
        var above: CGFloat = 0
        var below: CGFloat = 0
    }

    static func ink(_ lines: [String], size: CGFloat, digits: Bool = false) -> Ink {
        let font = font(size, digits: digits)
        let boxes = lines.map { text -> CGRect in
            let look: [NSAttributedString.Key: Any] = [.font: font, .tracking: tracking * size]
            return CTLineGetBoundsWithOptions(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: look)), .useGlyphPathBounds)
        }.filter { !$0.isNull && !$0.isInfinite }
        guard let first = boxes.first, let last = boxes.last else { return Ink(above: font.capHeight) }
        let left = boxes.map(\.minX).min() ?? 0
        return Ink(left: left, width: (boxes.map(\.maxX).max() ?? 0) - left, above: max(font.capHeight, first.maxY), below: max(0, -last.minY))
    }
}

private struct Words: ViewModifier {
    let weight: Font.Weight
    let scale: CGFloat
    @Environment(\.space) private var space
    @Environment(\.followsTextSize) private var followsTextSize
    @ScaledMetric(relativeTo: .body) private var textSize = 1.0

    func body(content: Content) -> some View {
        content
            .font(.system(size: space.text * scale * (followsTextSize ? max(1, textSize) : 1), weight: weight))
            .lineHeight(.multiple(factor: 1.2))
            .fixedSize(horizontal: false, vertical: true)
    }
}

extension EnvironmentValues {
    /// Running text grows with the text size that is set on the phone. The cards of the story are posters and do not, the
    /// screens around it do.
    @Entry var followsTextSize = false
}

extension View {
    /// Running text of a card: about 17 points on a phone, and `scale` times that.
    func words(_ weight: Font.Weight = .semibold, _ scale: CGFloat = 1) -> some View { modifier(Words(weight: weight, scale: scale)) }
}
