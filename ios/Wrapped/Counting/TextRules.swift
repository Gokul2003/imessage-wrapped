import Foundation

/// What a text is made of. The same rules as on the Mac: analysis/content.py for words and emoji, extract.py for the rest.
enum TextRules {
    /// Without the invisible sign that stands for a picture, and without spaces around it.
    static func clean(_ text: String) -> String {
        let all = text.unicodeScalars.filter { $0 != "\u{FFFC}" }
        guard let first = all.firstIndex(where: { !isSpace($0) }), let last = all.lastIndex(where: { !isSpace($0) }) else { return "" }
        return String(all[first...last])
    }

    // MARK: Words

    /// Letters, numbers and the underscore, in any script.
    static func isWord(_ s: Unicode.Scalar) -> Bool {
        if s.isASCII { return isLetter(s) || (s >= "0" && s <= "9") || s == "_" }
        switch s.properties.generalCategory {
        case .decimalNumber, .letterNumber, .otherNumber: return true
        default: return isLetter(s)
        }
    }

    static func isLetter(_ s: Unicode.Scalar) -> Bool {
        if s.isASCII { return (s >= "a" && s <= "z") || (s >= "A" && s <= "Z") }
        switch s.properties.generalCategory {
        case .uppercaseLetter, .lowercaseLetter, .titlecaseLetter, .modifierLetter, .otherLetter: return true
        default: return false
        }
    }

    static func isSpace(_ s: Unicode.Scalar) -> Bool { s.properties.isWhitespace || (0x1C...0x1F).contains(s.value) }

    static func isApostrophe(_ s: Unicode.Scalar) -> Bool { s == "'" || s == "\u{2019}" }

    /// "don't" is one word, "well-known" are two, and a web address is none, even in the middle of a word.
    static func wordCount(_ text: String) -> Int {
        let s = Array(text.unicodeScalars)
        var i = 0, words = 0, inside = false
        while i < s.count {
            if let end = endOfLink(s, from: i) {
                (i, inside) = (end, false)
                continue
            }
            if isWord(s[i]) {
                if !inside { words += 1 }
                inside = true
            } else {
                inside = inside && isApostrophe(s[i]) && i + 1 < s.count && isWord(s[i + 1]) && endOfLink(s, from: i + 1) == nil
            }
            i += 1
        }
        return words
    }

    private static func endOfLink(_ s: [Unicode.Scalar], from start: Int) -> Int? {
        func begins(_ word: StaticString) -> Int? {
            let end = start + word.utf8CodeUnitCount
            guard end < s.count, !isSpace(s[end]) else { return nil }
            for k in 0..<word.utf8CodeUnitCount {
                let c = s[start + k].value
                guard (c >= 65 && c <= 90 ? c + 32 : c) == UInt32(word.utf8Start[k]) else { return nil }
            }
            return end
        }
        guard ["h", "H", "w", "W"].contains(s[start]), var end = begins("https://") ?? begins("http://") ?? begins("www.") else { return nil }
        while end < s.count, !isSpace(s[end]) { end += 1 }
        return end
    }

    // MARK: Emoji

    /// Every emoji as a whole (a family, a flag, a keycap), without the tone of its skin.
    static func emoji(in text: String) -> [String] {
        text.utf8.allSatisfy { $0 < 128 } ? [] : text.compactMap(emoji)
    }

    private static func emoji(_ character: Character) -> String? {
        let all = character.unicodeScalars, first = all[all.startIndex]
        guard first.properties.isEmoji else { return nil }
        if first.isASCII, !all.contains("\u{20E3}") { return nil }                              // 1, but not 1️⃣
        if ["©", "®", "™", "▪", "▫"].contains(first), !all.contains(asPicture) { return nil }
        if (0x1F1E6...0x1F1FF).contains(first.value), all.count < 2 { return nil }              // Half a flag
        let plain = all.filter { !(0x1F3FB...0x1F3FF).contains($0.value) && $0 != asPicture && $0 != "\u{FE0E}" }
        // ❤ and ❤️ are the same one: the sign that asks for a picture is always put where it belongs
        return plain.isEmpty ? nil : String(plain.flatMap { $0.properties.isEmoji && !$0.properties.isEmojiPresentation ? [$0, asPicture] : [$0] })
    }

    private static let asPicture: Unicode.Scalar = "\u{FE0F}"

    // MARK: Tapbacks

    /// Android phones send a tapback as a text: 'Liked “see you”', 'Loved an image', '👍 to “see you”'. The quote has to be all there
    /// is: 'Loved “Titanic” so much' is a message.
    static func isTapback(_ text: String) -> Bool {
        guard text.unicodeScalars.contains(where: { $0 == "“" || $0 == "\"" }) || openings.contains(where: text.hasPrefix) else { return false }
        let visible = text.unicodeScalars.filter { !invisible.contains($0.value) }
        return String(visible).wholeMatch(of: tapback) != nil
    }

    private static let openings = ["Liked", "Loved", "Laughed", "Emphasized", "Disliked", "Questioned", "Reacted", "Removed"]
    /// Google Messages puts these around the parts.
    private static let invisible = Set<UInt32>([0xFEFF]).union(0x200A...0x200F).union(0x202A...0x202E).union(0x2060...0x2064)
    /// PLAINTEXT_REACTION_RE of extract.py
    nonisolated(unsafe) private static let tapback: Regex<AnyRegexOutput> = {
        let verb = #"(?:Liked|Loved|Laughed at|Emphasized|Disliked|Questioned|Reacted (?:with )?[^a-zA-Z\s]{1,16} to|Removed an? .{1,40}? from)"#
        let picture = "(?:image|photo|picture|movie|video|gif|sticker|attachment|audio message|voice message|link|file|location|contact|contact card)s?"
        let quote = "[“\"].*[”\"]", emoji = #"(?:[0-9#*]\x{fe0f}?\x{20e3}|[^\w\s\x00-\x7f“”]{1,16})"#
        return try! Regex(#"(?s)\s*(?:\#(verb) (?:\#(quote)|(?:an?|\d+) \#(picture))|\#(emoji) to \#(quote))\s*"#).matchingSemantics(.unicodeScalar)
    }()
}

extension String {
    init(_ scalars: some Sequence<Unicode.Scalar>) {
        self.init(String.UnicodeScalarView(scalars))
    }
}

/// Names in the order of the Mac: by the numbers of their letters, not by the alphabet of a country.
func comesBefore(_ a: String, _ b: String) -> Bool { a.unicodeScalars.lexicographicallyPrecedes(b.unicodeScalars) }
