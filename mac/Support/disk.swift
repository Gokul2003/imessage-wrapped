import AppKit
import SwiftUI

/// What stands beside the app's icon in the window of the disk image: draws FOLDER/window.png, and window@2x.png for sharp screens.
@main @MainActor
enum Picture {
    static func main() throws {
        let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true), size = CGSize(width: 1600, height: 1100)
        for (scale, name) in [(1.0, "window.png"), (2.0, "window@2x.png")] {
            let picture = ImageRenderer(content: Beside().frame(width: size.width, height: size.height, alignment: .topLeading).background(Color(.sRGB, red: 1, green: 0.761, blue: 0.102)))
            picture.scale = scale
            picture.isOpaque = true
            let dots = NSBitmapImageRep(cgImage: picture.cgImage!)
            dots.size = size
            try dots.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name))
        }
    }
}

/// The icon says it itself, in a chat bubble like those of the app. The colours are those of the page on the website that comes just
/// before, and a light one is needed: Finder writes the name under the icon in black, in dark mode too. The places belong to disk.py.
private struct Beside: View {
    let ink = Color(.sRGB, red: 0.055, green: 0.055, blue: 0.063)
    var body: some View {
        ZStack(alignment: .topLeading) {
            VStack(alignment: .leading, spacing: -22) { ForEach(["Double-click", "me."], id: \.self) { Text($0).font(.system(size: 76, weight: .black)).tracking(-4) } }
                .foregroundColor(ink).fixedSize()
                .padding(EdgeInsets(top: 8, leading: 28, bottom: 16, trailing: 34))
                .background(Bubble().fill(Color(.sRGB, red: 1, green: 0.953, blue: 0.878)))
                .offset(x: 212, y: 74)
            Text("Your Mac asks if you’re sure. Click Open.").font(.system(size: 19, weight: .bold)).tracking(-0.3)
                .foregroundColor(ink).fixedSize().offset(x: 220, y: 290)
        }
    }
}

/// With its tail at the bottom left
private struct Bubble: Shape {
    func path(in r: CGRect) -> Path {
        let round: CGFloat = 36, tail: CGFloat = 18
        var p = Path()
        p.move(to: CGPoint(x: r.minX - tail, y: r.maxY))
        p.addArc(center: CGPoint(x: r.minX - tail, y: r.maxY - tail), radius: tail, startAngle: .degrees(90), endAngle: .degrees(0), clockwise: true)
        p.addArc(tangent1End: CGPoint(x: r.minX, y: r.minY), tangent2End: CGPoint(x: r.midX, y: r.minY), radius: round)
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: r.minY), tangent2End: CGPoint(x: r.maxX, y: r.midY), radius: round)
        p.addArc(tangent1End: CGPoint(x: r.maxX, y: r.maxY), tangent2End: CGPoint(x: r.midX, y: r.maxY), radius: round)
        p.closeSubpath()
        return p
    }
}
