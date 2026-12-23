import SwiftUI

/// Display type as a drawing, for numbers and words that are set taller or wider than their font makes them.
enum Outline {
    /// 0 to 9, each in a box of 1 by 1: as wide as the space of a digit and as high as a digit. Round ones reach a little
    /// over the edge, as they do in the font.
    static let digits: [Path] = (0...9).map { value in
        let font = Display.font(200, digits: true) as CTFont
        guard let (path, width) = glyphs("\(value)", font) else { return Path() }
        return path.applying(CGAffineTransform(scaleX: 1 / width, y: 1 / CTFontGetCapHeight(font)))
    }

    /// The ink of `text` in a box of 1 by 1.
    static func text(_ text: String) -> Path {
        guard let (path, _) = glyphs(text, Display.font(200) as CTFont), !path.isEmpty else { return Path() }
        let box = path.boundingRect
        return path.applying(CGAffineTransform(translationX: -box.minX, y: -box.minY).concatenating(CGAffineTransform(scaleX: 1 / box.width, y: 1 / box.height)))
    }

    /// The outline with its top at 0, and the width it takes in a line.
    private static func glyphs(_ text: String, _ font: CTFont) -> (Path, CGFloat)? {
        let look: [NSAttributedString.Key: Any] = [.font: font, .tracking: Display.tracking * CTFontGetSize(font) * (text.count > 1 ? 1 : 0)]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: look))
        let whole = CGMutablePath()
        for run in CTLineGetGlyphRuns(line) as! [CTRun] {
            let count = CTRunGetGlyphCount(run)
            var glyphs = [CGGlyph](repeating: 0, count: count), places = [CGPoint](repeating: .zero, count: count)
            CTRunGetGlyphs(run, CFRange(), &glyphs)
            CTRunGetPositions(run, CFRange(), &places)
            let used = (CTRunGetAttributes(run) as NSDictionary)[kCTFontAttributeName] as! CTFont
            for (glyph, place) in zip(glyphs, places) {
                // Letters stand on their baseline and grow upwards, the screen counts downwards
                let flip = CGAffineTransform(a: 1, b: 0, c: 0, d: -1, tx: place.x, ty: CTFontGetCapHeight(font))
                if let path = CTFontCreatePathForGlyph(used, glyph, nil) { whole.addPath(path, transform: flip) }
            }
        }
        let width = CTLineGetTypographicBounds(line, nil, nil, nil)
        return width > 0 ? (Path(whole), width) : nil
    }
}

private extension Path {
    /// From a box of 1 by 1 to `rect`.
    func filling(_ rect: CGRect) -> Path {
        applying(CGAffineTransform(a: rect.width, b: 0, c: 0, d: rect.height, tx: rect.minX, ty: rect.minY))
    }
}

/// One digit that fills its frame.
struct Digit: Shape {
    let value: Int
    func path(in rect: CGRect) -> Path { Outline.digits[value].filling(rect) }
}

/// A word or number that fills its frame.
struct Stretched: Shape {
    private let outline: Path
    init(_ text: String) { outline = Outline.text(text) }
    func path(in rect: CGRect) -> Path { outline.filling(rect) }
}
