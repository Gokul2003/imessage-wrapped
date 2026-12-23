import SwiftUI

/// Drawings are kept as the path data of an SVG, because the web story draws the same ones.
/// `VectorPath("M0 0h10v10z")` is a Path in the units of that drawing.
struct VectorPath {
    let path: Path

    init(_ data: String) {
        var reader = Reader(data)
        path = reader.read()
    }

    private struct Reader {
        private let text: [UInt8]
        private var at = 0
        private var path = Path()
        private var here = CGPoint.zero, start = CGPoint.zero
        private var lastControl: CGPoint?
        private var lastCommand: UInt8 = 0

        init(_ data: String) { text = Array(data.utf8) }

        mutating func read() -> Path {
            var command: UInt8 = 0
            while skipBlanks() {
                if isLetter(text[at]) {
                    command = text[at]
                    at += 1
                } else if command == UInt8(ascii: "M") {
                    command = UInt8(ascii: "L")        // more points after a move are lines
                } else if command == UInt8(ascii: "m") {
                    command = UInt8(ascii: "l")
                } else if command == 0 || command == UInt8(ascii: "z") || command == UInt8(ascii: "Z") {
                    return path                        // not path data
                }
                guard run(command) else { return path }
                lastCommand = command | 0x20
            }
            return path
        }

        private mutating func run(_ command: UInt8) -> Bool {
            let relative = command >= UInt8(ascii: "a"), base = relative ? here : .zero
            func point(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: base.x + x, y: base.y + y) }
            switch command | 0x20 {
            case UInt8(ascii: "m"):
                guard let n = numbers(2) else { return false }
                here = point(n[0], n[1])
                start = here
                path.move(to: here)
            case UInt8(ascii: "l"):
                guard let n = numbers(2) else { return false }
                line(to: point(n[0], n[1]))
            case UInt8(ascii: "h"):
                guard let n = numbers(1) else { return false }
                line(to: CGPoint(x: base.x + n[0], y: here.y))
            case UInt8(ascii: "v"):
                guard let n = numbers(1) else { return false }
                line(to: CGPoint(x: here.x, y: base.y + n[0]))
            case UInt8(ascii: "c"):
                guard let n = numbers(6) else { return false }
                curve(to: point(n[4], n[5]), point(n[0], n[1]), point(n[2], n[3]))
            case UInt8(ascii: "s"):
                guard let n = numbers(4) else { return false }
                let first = lastCommand == UInt8(ascii: "c") || lastCommand == UInt8(ascii: "s") ? mirrored : here
                curve(to: point(n[2], n[3]), first, point(n[0], n[1]))
            case UInt8(ascii: "q"):
                guard let n = numbers(4) else { return false }
                bend(to: point(n[2], n[3]), point(n[0], n[1]))
            case UInt8(ascii: "t"):
                guard let n = numbers(2) else { return false }
                bend(to: point(n[0], n[1]), lastCommand == UInt8(ascii: "q") || lastCommand == UInt8(ascii: "t") ? mirrored : here)
            case UInt8(ascii: "a"):
                guard let r = numbers(3), let large = flag(), let sweep = flag(), let to = numbers(2) else { return false }
                arc(rx: abs(r[0]), ry: abs(r[1]), turn: r[2] * .pi / 180, large: large, sweep: sweep, to: point(to[0], to[1]))
            case UInt8(ascii: "z"):
                path.closeSubpath()
                here = start
            default:
                return false
            }
            return true
        }

        private var mirrored: CGPoint {
            guard let c = lastControl else { return here }
            return CGPoint(x: 2 * here.x - c.x, y: 2 * here.y - c.y)
        }

        private mutating func line(to point: CGPoint) {
            path.addLine(to: point)
            here = point
        }

        private mutating func curve(to point: CGPoint, _ c1: CGPoint, _ c2: CGPoint) {
            path.addCurve(to: point, control1: c1, control2: c2)
            (here, lastControl) = (point, c2)
        }

        private mutating func bend(to point: CGPoint, _ control: CGPoint) {
            path.addQuadCurve(to: point, control: control)
            (here, lastControl) = (point, control)
        }

        /// An elliptical arc as curves (SVG 1.1, appendix F.6).
        private mutating func arc(rx: CGFloat, ry: CGFloat, turn: CGFloat, large: Bool, sweep: Bool, to end: CGPoint) {
            guard rx > 0, ry > 0, end != here else { return line(to: end) }
            let c = cos(turn), s = sin(turn)
            let dx = (here.x - end.x) / 2, dy = (here.y - end.y) / 2
            let x = c * dx + s * dy, y = -s * dx + c * dy
            let grow = max(1, sqrt(x * x / (rx * rx) + y * y / (ry * ry)))
            let a = rx * grow, b = ry * grow
            let below = a * a * y * y + b * b * x * x
            var root = below > 0 ? sqrt(max(0, (a * a * b * b - below) / below)) : 0
            if large == sweep { root = -root }
            let cx = root * a * y / b, cy = -root * b * x / a
            let middle = CGPoint(x: c * cx - s * cy + (here.x + end.x) / 2, y: s * cx + c * cy + (here.y + end.y) / 2)
            let from = atan2((y - cy) / b, (x - cx) / a)
            var sweepAngle = atan2((-y - cy) / b, (-x - cx) / a) - from
            if sweep, sweepAngle < 0 { sweepAngle += 2 * .pi }
            if !sweep, sweepAngle > 0 { sweepAngle -= 2 * .pi }

            let pieces = max(1, Int((abs(sweepAngle) / (.pi / 2)).rounded(.up))), step = sweepAngle / CGFloat(pieces)
            let k = 4 / 3 * tan(step / 4)
            func place(_ x: CGFloat, _ y: CGFloat) -> CGPoint {
                CGPoint(x: middle.x + c * a * x - s * b * y, y: middle.y + s * a * x + c * b * y)
            }
            for i in 0..<pieces {
                let t = from + CGFloat(i) * step, u = t + step
                path.addCurve(to: i == pieces - 1 ? end : place(cos(u), sin(u)),
                              control1: place(cos(t) - k * sin(t), sin(t) + k * cos(t)),
                              control2: place(cos(u) + k * sin(u), sin(u) - k * cos(u)))
            }
            here = end
        }

        // MARK: Characters

        private func isLetter(_ c: UInt8) -> Bool { (c | 0x20) >= UInt8(ascii: "a") && (c | 0x20) <= UInt8(ascii: "z") }

        private mutating func skipBlanks() -> Bool {
            while at < text.count, text[at] <= 0x20 || text[at] == UInt8(ascii: ",") { at += 1 }
            return at < text.count
        }

        private mutating func numbers(_ count: Int) -> [CGFloat]? {
            var out: [CGFloat] = []
            while out.count < count {
                guard let n = number() else { return nil }
                out.append(n)
            }
            return out
        }

        private mutating func number() -> CGFloat? {
            guard skipBlanks() else { return nil }
            let first = at
            var dot = false, exponent = false
            while at < text.count {
                switch text[at] {
                case UInt8(ascii: "0")...UInt8(ascii: "9"): break
                case UInt8(ascii: "-"), UInt8(ascii: "+"):
                    if at != first, text[at - 1] | 0x20 != UInt8(ascii: "e") { return value(first) }
                case UInt8(ascii: "."):
                    if dot || exponent { return value(first) }        // ".5.5" is two numbers
                    dot = true
                case UInt8(ascii: "e"), UInt8(ascii: "E"): exponent = true
                default: return value(first)
                }
                at += 1
            }
            return value(first)
        }

        private func value(_ first: Int) -> CGFloat? {
            Double(String(decoding: text[first..<at], as: UTF8.self)).map { CGFloat($0) }
        }

        /// The two flags of an arc may be written without anything between them.
        private mutating func flag() -> Bool? {
            guard skipBlanks(), text[at] == UInt8(ascii: "0") || text[at] == UInt8(ascii: "1") else { return nil }
            at += 1
            return text[at - 1] == UInt8(ascii: "1")
        }
    }
}

/// A drawing scaled to fit its frame. `box` is the viewBox of the SVG it comes from.
struct Drawing: Shape {
    let path: Path
    let box: CGRect

    init(_ data: String, box: CGRect) {
        path = VectorPath(data).path
        self.box = box
    }

    func path(in rect: CGRect) -> Path {
        let scale = min(rect.width / box.width, rect.height / box.height)
        return path.applying(CGAffineTransform(translationX: -box.midX, y: -box.midY)
            .concatenating(.init(scaleX: scale, y: scale))
            .concatenating(.init(translationX: rect.midX, y: rect.midY)))
    }
}
