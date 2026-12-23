// Turns SVG files into PNG files with what macOS already has: swift render_svg.swift in.svg out.png 640 [in2.svg out2.png 320 ...]
import AppKit

let words = Array(CommandLine.arguments.dropFirst())
guard !words.isEmpty, words.count % 3 == 0 else {
    fatalError("usage: swift render_svg.swift in.svg out.png pixels [...]")
}
for at in stride(from: 0, to: words.count, by: 3) {
    guard let image = NSImage(contentsOfFile: words[at]), let pixels = Int(words[at + 2]),
          let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels, bitsPerSample: 8,
                                        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                                        bytesPerRow: 0, bitsPerPixel: 0) else { fatalError("cannot draw \(words[at])") }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    NSGraphicsContext.current?.imageInterpolation = .high
    image.draw(in: NSRect(x: 0, y: 0, width: pixels, height: pixels))
    NSGraphicsContext.restoreGraphicsState()
    try! bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: words[at + 1]))
}
