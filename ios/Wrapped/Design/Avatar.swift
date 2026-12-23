import CryptoKit
import ImageIO
import SwiftUI

/// The picture of a person or a group, or their initials on a colour that is always the same for that name.
struct Avatar: View {
    let name: String
    let photo: Photo?
    let initials: String

    init(_ story: Story, _ person: String) {
        self.init(name: person, photo: story.photos[person], initials: story.initials[person])
    }

    /// A group brings its own picture, also when it has none: a group that is called like a person must not get their face.
    init(_ story: Story, group: String, photo: Photo?) {
        self.init(name: group, photo: photo, initials: story.initials[group])
    }

    private init(name: String, photo: Photo?, initials: String?) {
        self.name = name
        self.photo = photo
        self.initials = initials ?? Self.letters(of: name)
    }

    /// It fills the frame it is given; the caller clips it to a circle or a bubble.
    var body: some View {
        if let image = photo.flatMap(PhotoCache.image) {
            FaceFill(image: image).accessibilityLabel(name)
        } else {
            let colours = Self.colours(for: name)
            GeometryReader { box in
                let side = min(box.size.width, box.size.height)
                Text(initials)
                    .font(.system(size: side * (initials.count > 1 ? 0.42 : 0.5), weight: .heavy))
                    .tracking(initials.count > 1 ? -0.03 * side * 0.42 : 0)
                    .foregroundStyle(colours.ink)
                    .minimumScaleFactor(0.5)
                    .lineLimit(1)
                    .frame(width: box.size.width, height: box.size.height)
            }
            .background(colours.paper)
            .accessibilityElement()
            .accessibilityLabel(name)
        }
    }

    /// Readable together, and none of them close to the background of a card.
    private static let pairs: [(paper: Color, ink: Color)] = [
        (Color(hex: 0x6CC9FF), Palette.ink), (Color(hex: 0xC3A6FF), Palette.ink), (Color(hex: 0x8FEBC0), Palette.ink), (Color(hex: 0xFF9A3D), Palette.ink),
        (Color(hex: 0x0B7A4B), Palette.cream), (Color(hex: 0x8A1C6E), Palette.cream), (Color(hex: 0x1B2C7A), Palette.cream), (Color(hex: 0xC2185B), Palette.cream),
    ]

    /// The same choice as the web story: MD5 of the name, modulo eight.
    static func colours(for name: String) -> (paper: Color, ink: Color) {
        pairs[Int(Array(Insecure.MD5.hash(data: Data(name.utf8))).last! % 8)]
    }

    /// Only for a name the Mac sent no initials for.
    static func letters(of name: String) -> String {
        let letters = name.split(separator: " ").compactMap { $0.first { $0.isLetter || $0.isNumber } }
        guard let first = letters.first else { return name.first.map(String.init) ?? "?" }
        return letters.count > 1 ? "\(first)\(letters.last!)".uppercased() : "\(first)".uppercased()
    }
}

extension Avatar {
    func circle(_ size: CGFloat) -> some View {
        frame(width: size, height: size).clipShape(Circle())
    }
}

/// A picture that fills its frame. Faces are mostly in the upper part, so a tall frame shows more of the top.
private struct FaceFill: View {
    let image: CGImage

    var body: some View {
        GeometryReader { box in
            let (w, h) = (CGFloat(image.width), CGFloat(image.height))
            let scale = max(box.size.width / max(1, w), box.size.height / max(1, h))
            Image(decorative: image, scale: 1)
                .resizable()
                .interpolation(.high)
                .frame(width: w * scale, height: h * scale)
                .offset(x: (box.size.width - w * scale) / 2, y: (box.size.height - h * scale) * 0.34)
        }
        .clipped()
    }
}

/// Every picture is decoded once.
@MainActor
enum PhotoCache {
    private static var images: [Photo: CGImage] = [:]

    static func image(_ photo: Photo) -> CGImage? {
        if let known = images[photo] { return known }
        let now = [kCGImageSourceShouldCacheImmediately: true] as CFDictionary
        guard let source = CGImageSourceCreateWithData(photo.data as CFData, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, now) else { return nil }
        images[photo] = image
        return image
    }

    static func clear() { images = [:] }
}
