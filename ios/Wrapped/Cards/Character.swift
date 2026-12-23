import SwiftUI

/// The chat bubble on legs that stands for a texting type. It is as large as its frame allows, and it never stands quite still.
///
/// The drawings are the ones of the web story (story/cards_habits.py), in the units of its SVGs.
struct Mascot: View {
    private let parts: [Part]
    /// What the drawing takes up, with the body in the middle.
    private let box: CGRect
    @Environment(\.cardTime) private var time

    init(_ id: String?) {
        parts = Self.parts(of: id)
        let all = parts.flatMap(\.pieces).map(\.bounds).reduce(CGRect.null) { $0.union($1) }
        let half = max(Self.middle - all.minX, all.maxX - Self.middle)
        box = CGRect(x: Self.middle - half, y: all.minY, width: 2 * half, height: all.height)
    }

    var body: some View {
        // The canvas is larger than the frame, or a jump would be cut off at its edge
        let bleed: CGFloat = 40
        Canvas { canvas, size in
            let scale = (size.width - 2 * bleed) / box.width
            canvas.translateBy(x: bleed, y: bleed)
            canvas.scaleBy(x: scale, y: scale)
            canvas.translateBy(x: -box.minX, y: -box.minY)
            for part in parts { part.draw(in: canvas, at: time) }
        }
        .padding(-bleed)
        .aspectRatio(box.width / box.height, contentMode: .fit)
        .accessibilityHidden(true)
    }

    private static let middle: CGFloat = 162

    // MARK: Who is who

    /// The id of a persona in story/data.py. Anybody else waves.
    private static func parts(of id: String?) -> [Part] {
        switch id {
        case "rapid": [speed, runningLegs, runningArms, bubble, eyesAhead, openMouth, bolt]
        case "nightowl": [moon, legs, arms, bubble, sleepyEyes, smallMouth, nightcap]
        case "butterfly": [wings, feelers, legs, arms, bubble, eyes, openMouth]
        case "group": [friendLeft, friendRight, legs, arms, bubble, happyEyes, openMouth]
        case "onechat": [legs, holdingArms, bubble, happyEyes, openMouth, foamFinger]
        case "novelist": [legs, holdingArms, bubble, glasses, lenses, smile, pencil]
        case "brief": [legs, holdingArms, bubble, happyEyes, smile, lollipop]
        case "emoji": [legs, holdingArms, bubble, heartEyes, openMouth, beret, brush]
        case "regular": [legs, holdingArms, bubble, eyes, smile, calendar]
        case "even": [legs, liftingArms, bubble, eyes, smile, barbell]
        case "allrounder": [legs, raisedArms, bubble, eyesUp, openMouth] + juggling
        default: [legs, wavingArms, bubble, eyes, smile, hand]
        }
    }

    // MARK: The body

    private static let bubble = Part([
        .shape("M132 66h60a62 62 0 0 1 62 62v14q0 34-22 50 8 18 30 24-34 6-58-12-6 2-12 2h-60a62 62 0 0 1-62-62v-16a62 62 0 0 1 62-62Z", Palette.cobalt),
    ])

    /// Feet stay on the ground while the body moves, and the legs reach far enough into it.
    private static let legs = Part([.line("M136 188v64h-18M188 188v64h18", 12)], .still)
    private static let runningLegs = Part([.line("M128 198 98 222 70 206M70 206l-12 14M192 198l30 26-14 30h20", 12)])

    private static let arms = Part([.line("M76 150q-28 10-26 44M246 150q28 10 26 44", 12)])
    private static let wavingArms = Part([.line("M76 150q-28 10-26 44M246 146q34-10 36-54", 12)])
    private static let runningArms = Part([.line("M78 146q-34 0-42 30M244 158q22 14 40-8", 12)])
    private static let holdingArms = Part([.line("M76 150q-28 10-26 44M244 160q26 14 36-14", 12)])
    private static let raisedArms = Part([.line("M76 144q-38-10-40-66M248 144q38-10 40-66", 12)])
    private static let liftingArms = Part([.line("M76 144q-40-12-38-94M248 144q40-12 38-94", 12)])

    // MARK: The face

    private static func pair(_ y: CGFloat, look x: CGFloat, _ down: CGFloat, at left: CGFloat = 134) -> [Piece] {
        [.dot(left, y, 19, Palette.cream), .dot(left + 56, y, 19, Palette.cream), .dot(left + x, y + down, 9.5), .dot(left + 56 + x, y + down, 9.5)]
    }
    private static let eyes = Part(pair(124, look: 4, 2), .blink)
    private static let eyesAhead = Part(pair(126, look: 8, 1, at: 146), .blink)
    private static let eyesUp = Part(pair(124, look: 3, -9), .blink)
    private static let sleepyEyes = Part(pair(126, look: 0, 6) + [
        .shape("M113 127a21 21 0 0 1 42 0ZM169 127a21 21 0 0 1 42 0Z", Color(hex: 0x1B34C9)),
    ])
    private static let heartEyes = Part([
        .shape("M134 146c-34-22-22-44-8-42 5 1 8 7 8 7s3-6 8-7c14-2 26 20-8 42ZM190 146c-34-22-22-44-8-42 5 1 8 7 8 7s3-6 8-7c14-2 26 20-8 42Z", Palette.pink),
    ])
    private static let happyEyes = Part([.line("M116 130q18-24 36 0M172 130q18-24 36 0", 8, Palette.cream)])
    private static let glasses = Part([.line("M156 122q6-6 12 0M112 120 88 114M212 120l24-6", 7, Palette.cream), .ring(134, 124, 22, 7), .ring(190, 124, 22, 7)])
    private static let lenses = Part([.dot(134, 124, 8.5, Palette.cream), .dot(190, 124, 8.5, Palette.cream)], .blink)

    private static let smile = Part([.line("M138 160q24 22 48 0", 8)])
    private static let openMouth = Part([.shape("M134 156h56q-2 32-28 32t-28-32Z", Palette.ink), .shape("M147 180q15-12 30 0-6 8-15 8t-15-8Z", Palette.coral)])
    private static let smallMouth = Part([Piece(Path(ellipseIn: CGRect(x: 154, y: 159, width: 16, height: 18)), Palette.ink)])

    // MARK: Behind them

    private static let speed = Part([.line("M4 92h44M-14 124h52M8 238h34", 9)], .zip)
    private static let moon = Part([
        // Not cream as on the web, where it runs into the bobble of the cap
        .shape("M300 4A42 42 0 1 0 330 62 36 36 0 0 1 300 4Z", Palette.sun),
        Piece(.star(CGPoint(x: 24, y: 60), 17, 6, points: 4), Palette.cream), Piece(.star(CGPoint(x: 72, y: 18), 11, 4, points: 4), Palette.cream),
        Piece(.star(CGPoint(x: 4, y: 206), 10, 3.5, points: 4), Palette.cream),
    ], .still)
    private static let wings = Part([
        .shape("M96 128C70 10-28 4-18 78c4 28 40 48 114 50Z", Palette.coral, line: 6), .shape("M96 134C20 130-14 160 4 194c18 32 78 20 92-60Z", Palette.sun, line: 6),
        .shape("M228 128C254 10 352 4 342 78c-4 28-40 48-114 50Z", Palette.coral, line: 6), .shape("M228 134c76-4 110 26 92 60-18 32-78 20-92-60Z", Palette.sun, line: 6),
    ], .flap)
    private static let feelers = Part([.line("M140 70Q132 34 108 28M184 70q8-36 32-42", 8), .dot(106, 27, 8), .dot(218, 27, 8)])
    private static let friendLeft = Part([
        .shape("M20 24h52a34 34 0 0 1 34 34v22a34 34 0 0 1-34 34H34q-12 12-34 14 12-10 10-24-24-8-24-30V58a34 34 0 0 1 34-34Z", Palette.coral),
        .dot(30, 66, 10, Palette.cream), .dot(62, 66, 10, Palette.cream), .dot(33, 67, 5), .dot(65, 67, 5),
    ], .hop(0))
    private static let friendRight = Part([
        .shape("M258 6h50a34 34 0 0 1 34 34v22q0 22-22 30-2 14 10 24-22-2-34-14h-38a34 34 0 0 1-34-34V40a34 34 0 0 1 34-34Z", Palette.sun),
        .dot(268, 46, 10, Palette.cream), .dot(300, 46, 10, Palette.cream), .dot(265, 48, 5), .dot(297, 48, 5),
    ], .hop(0.5))

    // MARK: What they wear and hold

    private static let bolt = Part([
        .shape("M296 84 268 130h17l-9 38 34-50h-18l12-34Z", Palette.sun, line: 6), .line("M84 92q78-34 156 0", 15, Palette.coral, .butt),
    ])
    private static let nightcap = Part([
        .shape("M92 90Q120 14 196 24q46 8 66 50-38-18-60 8l6 14Q150 70 92 90Z", Palette.coral), .dot(264, 82, 14, Palette.cream),
        .line("M86 98q70-36 144 2", 16, Palette.cream),
    ])
    private static let foamFinger = Part([
        .shape("M268 84V32a15 15 0 0 1 30 0v44h12a14 14 0 0 1 14 14v40a16 16 0 0 1-16 16h-38a16 16 0 0 1-16-16V108q-14-6-10-18t24-6Z", Palette.coral, line: 6),
        .line("M282 100l8-5v32", 8, Palette.cream),
    ]).turned(10, around: CGPoint(x: 284, y: 124))
    private static let pencil = Part([
        .shape("M266 40h30v112l-15 30-15-30Z", Palette.sun, line: 6), .shape("M266 40h30v-8a15 15 0 0 0-30 0Z", Palette.coral, line: 6), .line("M266 152h30", 6),
    ]).turned(14, around: CGPoint(x: 281, y: 140))
    private static let lollipop = Part([
        .line("M281 150V92", 8), .dot(281, 62, 33, Palette.sun, line: 6), .line("M281 62q8-10 14 0t-12 14-24-14 26-22", 7, Palette.coral),
    ])
    private static let beret = Part([.shape("M84 92Q64 44 146 34q98-8 104 40-8 20-54 10-58-10-112 8Z", Palette.coral), .line("M160 36l6-16", 8, Palette.coral)])
    private static let brush = Part([
        .line("M280 168V84", 8), .shape("M270 84h20l2-20q-2-18-12-26-10 8-12 26Z", Palette.sun, line: 6),
    ]).turned(16, around: CGPoint(x: 280, y: 130))
    private static let calendar = Part([
        .block(252, 112, 66, 64, corner: 9, Palette.cream), .line("M255 131h60", 15, Palette.coral, .butt), .line("M269 154l11 11 21-21", 8),
    ])
    private static let barbell = Part([
        .line("M-8 46h340", 8), .block(-6, 10, 20, 72, corner: 8, Palette.sun), .block(310, 10, 20, 72, corner: 8, Palette.sun),
        .block(-22, 22, 16, 48, corner: 7, Palette.coral), .block(330, 22, 16, 48, corner: 7, Palette.coral),
    ])
    /// One after the other goes up.
    private static let juggling = [
        Part([.dot(50, 26, 20, Palette.coral, line: 6)], .hop(0)),
        Part([.block(144, -8, 36, 36, corner: 5, Palette.sun)], .hop(0.33)).turned(14, around: CGPoint(x: 162, y: 10)),
        Part([.shape("M276 4l24 40h-48Z", Palette.cream, line: 6)], .hop(0.67)),
    ]
    private static let hand = Part([.dot(283, 86, 13)])
}

/// Pieces that move together.
private struct Part {
    var pieces: [Piece]
    let move: Move

    init(_ pieces: [Piece], _ move: Move = .bob) { (self.pieces, self.move) = (pieces, move) }

    func turned(_ degrees: CGFloat, around point: CGPoint) -> Part {
        var part = self
        for i in pieces.indices { part.pieces[i].path = pieces[i].path.applying(CGAffineTransform.identity.turned(degrees, around: point)) }
        return part
    }

    func draw(in canvas: GraphicsContext, at time: Double) {
        var canvas = canvas
        let now = move.at(time)
        canvas.concatenate(now.place)
        canvas.opacity = now.opacity
        for piece in pieces {
            if let fill = piece.fill { canvas.fill(piece.path, with: .color(fill)) }
            if piece.width > 0 { canvas.stroke(piece.path, with: .color(piece.line), style: StrokeStyle(lineWidth: piece.width, lineCap: piece.cap, lineJoin: .round)) }
        }
    }
}

private enum Move {
    case still
    /// With the body, which bends its knees.
    case bob
    /// The same, and the eyes close for a moment now and then.
    case blink
    case flap
    /// Up and down on its own, some part of a round later than the others.
    case hop(Double)
    /// Past, like the air around somebody who runs.
    case zip

    func at(_ time: Double) -> (place: CGAffineTransform, opacity: Double) {
        guard time.isFinite else { return (.identity, 1) }
        let up = Self.wave(time - 0.8, 1.7)
        let bob = CGAffineTransform(translationX: 0, y: -7 * up).turned(1.5 * up, around: CGPoint(x: 162, y: 256))
        switch self {
        case .still: return (.identity, 1)
        case .bob: return (bob, 1)
        case .blink:
            let shut = max(0, 1 - abs(time.truncatingRemainder(dividingBy: 3.6) - 2.6) / 0.11)
            return (CGAffineTransform(scaleX: 1, y: 1 - 0.92 * shut, around: CGPoint(x: 162, y: 124)).concatenating(bob), 1)
        case .flap: return (CGAffineTransform(scaleX: 1 - 0.24 * Self.wave(time - 0.8, 1.1), y: 1, around: CGPoint(x: 162, y: 130)).concatenating(bob), 1)
        case .hop(let part): return (CGAffineTransform(translationX: 0, y: -10 * Self.wave(time + 2 * part, 2)), 1)
        case .zip:
            let part = (time / 0.9).truncatingRemainder(dividingBy: 1)
            return (CGAffineTransform(translationX: 18 - 40 * part, y: 0), sin(.pi * part))
        }
    }

    /// From 0 to 1 and back, soft at both ends.
    private static func wave(_ time: Double, _ seconds: Double) -> Double { time > 0 ? (1 - cos(2 * .pi * time / seconds)) / 2 : 0 }
}

/// One shape with its colours.
private struct Piece {
    var path: Path
    var fill: Color?
    var line = Palette.ink
    var width: CGFloat = 0
    var cap = CGLineCap.round

    init(_ path: Path, _ fill: Color? = nil, line: Color = Palette.ink, width: CGFloat = 0, cap: CGLineCap = .round) {
        (self.path, self.fill, self.line, self.width, self.cap) = (path, fill, line, width, cap)
    }

    /// `line` is the width of its ink outline.
    static func shape(_ data: String, _ fill: Color, line: CGFloat = 0) -> Piece { Piece(VectorPath(data).path, fill, width: line) }
    static func line(_ data: String, _ width: CGFloat, _ colour: Color = Palette.ink, _ cap: CGLineCap = .round) -> Piece {
        Piece(VectorPath(data).path, line: colour, width: width, cap: cap)
    }
    static func dot(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat, _ fill: Color = Palette.ink, line: CGFloat = 0) -> Piece { Piece(circle(x, y, radius), fill, width: line) }
    static func ring(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat, _ width: CGFloat) -> Piece { Piece(circle(x, y, radius), line: Palette.cream, width: width) }
    static func block(_ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat, corner: CGFloat, _ fill: Color) -> Piece {
        Piece(Path(roundedRect: CGRect(x: x, y: y, width: width, height: height), cornerRadius: corner), fill, width: 6)
    }

    private static func circle(_ x: CGFloat, _ y: CGFloat, _ radius: CGFloat) -> Path {
        Path(ellipseIn: CGRect(x: x - radius, y: y - radius, width: 2 * radius, height: 2 * radius))
    }

    var bounds: CGRect { path.boundingRect.insetBy(dx: -width / 2, dy: -width / 2) }
}

private extension CGAffineTransform {
    init(scaleX x: CGFloat, y: CGFloat, around point: CGPoint) {
        self = CGAffineTransform(translationX: point.x, y: point.y).scaledBy(x: x, y: y).translatedBy(x: -point.x, y: -point.y)
    }

    func turned(_ degrees: CGFloat, around point: CGPoint) -> CGAffineTransform {
        translatedBy(x: point.x, y: point.y).rotated(by: degrees * .pi / 180).translatedBy(x: -point.x, y: -point.y)
    }
}

extension Path {
    /// A star whose points reach from `inner` to `outer`.
    static func star(_ middle: CGPoint, _ outer: CGFloat, _ inner: CGFloat, points: Int) -> Path {
        Path { path in
            path.addLines((0..<points * 2).map { i in
                let radius = i.isMultiple(of: 2) ? outer : inner, angle = CGFloat.pi * CGFloat(i) / CGFloat(points)
                return CGPoint(x: middle.x + radius * sin(angle), y: middle.y - radius * cos(angle))
            })
            path.closeSubpath()
        }
    }
}
