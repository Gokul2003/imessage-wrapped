import SwiftUI

/// The colours of the story. Flat, loud, and each one readable with either ink or cream on it.
enum Palette {
    static let ink = Color(hex: 0x0E0E10)
    static let cream = Color(hex: 0xFFF3E0)
    static let cobalt = Color(hex: 0x2B4BFF)
    static let coral = Color(hex: 0xFF5A3C)
    static let lime = Color(hex: 0xD4FF3A)
    static let pink = Color(hex: 0xFF9BD2)
    static let violet = Color(hex: 0x6B2BFF)
    static let teal = Color(hex: 0x00C2A8)
    static let sun = Color(hex: 0xFFC21A)
    /// The buttons of iOS, where the app shows what to tap there.
    static let apple = Color(hex: 0x0A6CFF)

    /// One colour per person, the same on every card. Ink is readable on all of them.
    static let people: [Color] = [coral, teal, pink, sun, lime]
    static let morePeople: [Color] = [cream, Color(hex: 0xB9A3FF), Color(hex: 0x8FD8FF), Color(hex: 0xFFB38A), Color(hex: 0xB8F0CF),
                                      Color(hex: 0xF3C6FF), Color(hex: 0xD9D3C4)]
}

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB, red: Double(hex >> 16 & 0xFF) / 255, green: Double(hex >> 8 & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
    }
}

extension Story {
    /// name -> colour for everybody who can appear on more than one card.
    var personColours: [String: Color] {
        var colours: [String: Color] = [:]
        for (person, colour) in zip(topPeople, Palette.people) where colours[person.name] == nil {
            colours[person.name] = colour
        }
        var spare = Palette.morePeople[...]
        for name in (periods?.items ?? []).compactMap(\.name) where colours[name] == nil {
            colours[name] = spare.popFirst() ?? Palette.cream
        }
        return colours
    }
}
