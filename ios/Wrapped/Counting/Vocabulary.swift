import Foundation

/// The words that can be part of a saying: ordinary English and common text-speak. A name, a private topic, or a word that no dictionary
/// has is never shown, and not even kept. The lists are those of story/data.py; ios/Tools/make_words.py puts them into one file.
struct Vocabulary: Sendable {
    /// Words that say little on their own: a saying needs something beyond these.
    let plain: Set<String>
    /// A phrase that begins or ends on one of these reads as cut off.
    let badStart: Set<String>, badEnd: Set<String>
    private let shorthand: Set<String>, hidden: Set<String>
    /// "we're" is not "were". All others are one word with and without the apostrophe.
    private let withApostrophe: Set<String>
    private let dictionary: WordList, proper: WordList

    init(_ data: Data) throws {
        let text = try (data as NSData).decompressed(using: .zlib) as Data
        /// The line that begins with `name`.
        func bytes(_ name: String) throws -> Data {
            guard let start = text.range(of: Data("\n\(name) ".utf8))?.upperBound else { throw CocoaError(.fileReadCorruptFile) }
            return text[start..<(text.range(of: Data("\n".utf8), in: start..<text.endIndex)?.lowerBound ?? text.endIndex)]
        }
        func words(_ name: String) throws -> Set<String> { Set(String(decoding: try bytes(name), as: UTF8.self).split(separator: " ").map(String.init)) }
        plain = try words("plain")
        badStart = try words("bad_start")
        badEnd = try words("bad_end")
        shorthand = try words("shorthand")
        hidden = try words("private")
        withApostrophe = try words("keep_apostrophe")
        dictionary = WordList(bytes: Array(try bytes("dictionary")))
        proper = WordList(bytes: Array(try bytes("proper")))
    }

    /// The one that comes with the app.
    static let standard: Vocabulary? = Bundle.main.url(forResource: "Words", withExtension: "deflate").flatMap { try? Vocabulary(Data(contentsOf: $0)) }

    /// "don't", "don’t" and "dont" are one word.
    func word(of form: String) -> String { withApostrophe.contains(form) ? form : form.replacing("'", with: "") }

    func isOrdinary(_ word: String) -> Bool {
        if hidden.contains(word) { return false }
        let letters = Array(word.utf8)
        return !proper.contains(letters) && (shorthand.contains(word) || plain.contains(word) || isKnown(letters))
    }

    private static let endings: [([UInt8], [UInt8])] = [("s", ""), ("es", ""), ("ies", "y"), ("d", ""), ("ed", ""), ("ied", "y"), ("ing", ""), ("ing", "e"),
                                                        ("er", ""), ("er", "e"), ("est", ""), ("est", "e"), ("iest", "y"), ("ly", "")].map { (Array($0.utf8), Array($1.utf8)) }

    /// In the dictionary, also with a common ending: "stopped", "funnier".
    private func isKnown(_ word: [UInt8]) -> Bool {
        dictionary.contains(word) || Self.endings.contains { end, instead in
            guard word.count >= end.count, word.suffix(end.count).elementsEqual(end) else { return false }
            let stem = word.dropLast(end.count) + instead
            return dictionary.contains(stem) || (stem.count > 3 && stem.last == stem.dropLast().last && dictionary.contains(stem.dropLast()))
        }
    }

    // MARK: Reading a text

    enum Word {
        /// A number, a sign or a link: no phrase goes on over it.
        case pause
        case unusual(capital: Bool)
        /// In small letters, with its apostrophe.
        case ordinary(form: String, capital: Bool)
    }

    /// Takes a text apart for the sayings: `_tokens` of story/data.py.
    func read(_ text: String, _ found: (Word) -> Void) {
        for piece in text.unicodeScalars.split(whereSeparator: TextRules.isSpace) {
            if Self.isLink(piece) {
                found(.pause)
                continue
            }
            let s = piece.map { $0 == "\u{2019}" || $0 == "\u{2018}" ? "'" : $0 }
            var i = 0
            while i < s.count {
                let start = i
                if s[i] == "'" {
                    i += 1
                } else if TextRules.isLetter(s[i]) {
                    while i < s.count, TextRules.isLetter(s[i]) || (s[i] == "'" && i + 1 < s.count && TextRules.isLetter(s[i + 1])) { i += 1 }
                    let typed = String(s[start..<i]), form = typed.lowercased()
                    // Shouting and "I'll" say nothing about a name
                    let capital = typed.first!.isUppercase && typed != typed.uppercased() && !typed.hasPrefix("I'")
                    found(isOrdinary(word(of: form)) ? .ordinary(form: form, capital: capital) : .unusual(capital: capital))
                } else {
                    let isWord = TextRules.isWord(s[i])
                    while i < s.count, s[i] != "'", TextRules.isWord(s[i]) == isWord { i += 1 }
                    found(.pause)
                }
            }
        }
    }

    private static let endsOfLinks: Set = ["com", "org", "net", "edu", "gov", "io", "gg", "ly", "me", "co", "app"]

    /// Everything with an @, or that looks like the address of a page: "example.com/a", but not "ok.then".
    private static func isLink(_ piece: Substring.UnicodeScalarView) -> Bool {
        if piece.contains("@") { return true }
        guard piece.contains(".") || piece.contains(":") else { return false }
        let text = String(piece).lowercased()
        if text.contains("http://") || text.contains("https://") || text.contains("www.") { return true }
        return text.unicodeScalars.split(separator: ".", omittingEmptySubsequences: false).dropFirst().contains {
            endsOfLinks.contains(String($0.prefix(while: TextRules.isWord)))
        }
    }
}

/// Sorted words with a space between them, as they are in the file. As a Set they would take ten times the memory.
private struct WordList: Sendable {
    let bytes: [UInt8]

    func contains(_ word: some Collection<UInt8>) -> Bool {
        let space = UInt8(ascii: " ")
        var low = 0, high = bytes.count
        while low < high {
            var start = (low + high) / 2, end = start
            while start > low, bytes[start - 1] != space { start -= 1 }
            while end < high, bytes[end] != space { end += 1 }
            let middle = bytes[start..<max(start, end)]
            if middle.elementsEqual(word) { return true }
            if middle.lexicographicallyPrecedes(word) { low = end + 1 } else { high = start }
        }
        return false
    }
}
