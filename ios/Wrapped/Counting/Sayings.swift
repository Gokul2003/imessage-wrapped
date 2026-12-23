import Foundation

/// Phrases of two to four words that are yours: `_phrases` of story/data.py. Yours means that you use it more than the people who text you. It
/// also has to be set (its rarest word is mostly in it), spread over chats, days and months, and made of ordinary words. Works on the
/// numbers of the ledger. There is no text to look at.
struct Sayings {
    private let counter: StoryCounter, vocabulary: Vocabulary
    /// Your texts and those of the others, without the ones that have no two words in a row.
    private let own: [Int], theirs: [Int]
    private let received: Int
    private let monthsWritten: Int, isLongHistory: Bool
    /// For every string of the ledger: which word it is. "don't" and "dont" are one.
    private var wordOf: [UInt32], words: [String]

    init(_ counter: StoryCounter, _ vocabulary: Vocabulary) {
        (self.counter, self.vocabulary) = (counter, vocabulary)
        own = counter.all.indices.filter { counter.all[$0].isFromMe }
        theirs = counter.all.indices.filter { !counter.all[$0].isFromMe && counter.ledger.words(of: counter.all[$0].row).count > 1 }
        received = counter.all.count - own.count
        let days = Set(own.map { counter.all[$0].day }).map(Day.init(number:))
        monthsWritten = Set(days.map { $0.year * 12 + $0.month }).count
        isLongHistory = Set(days.map(\.year)).count >= 4
        words = []
        wordOf = []
        var numbers: [String: UInt32] = [:]
        for form in counter.ledger.strings {
            let word = vocabulary.word(of: form)
            if numbers[word] == nil {
                numbers[word] = UInt32(words.count)
                words.append(word)
            }
            wordOf.append(numbers[word]!)
        }
    }

    private func text(_ item: Int) -> ArraySlice<UInt32> { counter.ledger.words(of: counter.all[item].row) }

    /// A phrase as one number: up to four words of 16 bits, each one more than its place in `frequent`.
    private typealias Phrase = UInt64

    private struct Candidate {
        /// Your texts with it, in `counter.all`.
        var mine: [Int32] = []
        var theirs = 0, places = 0
        /// How often its second, third and fourth word had a capital letter.
        var capitals = SIMD3<Int32>()
    }

    private struct Saying {
        var words: [String], key: String, phrase: Phrase
        var count: Int, score: Double, isEcho: Bool
    }

    var story: [Story.Phrase] {
        guard own.count >= 200 else { return [] }
        let least = max(8, own.count / 8000)
        let (frequent, uses) = frequentWords(least)
        guard !frequent.isEmpty, frequent.count < 65_535 else { return [] }
        var small = [UInt16](repeating: 0, count: words.count)
        for (i, word) in frequent.enumerated() { small[Int(word)] = UInt16(i + 1) }
        let names = names, isProper = properNouns()

        var sayings: [Saying] = []
        for (phrase, found) in candidates(least, small) {
            let places = (0..<4).map { Int(phrase >> (16 * UInt64($0)) & 0xFFFF) }.filter { $0 > 0 }.reversed().map { $0 - 1 }
            let spelled = places.map { words[Int(frequent[$0])] }
            guard !places.contains(where: { isProper[Int(frequent[$0])] }), capitalShare(found, spelled.count) < 0.25, isPossible(spelled, names) else { continue }
            let isEcho = Set(spelled).count == 1
            guard let score = score(found, rarest: places.map { uses[$0] }.min()!, isEcho: isEcho), score >= 1.5 else { continue }
            sayings.append(.init(words: spelled, key: spelled.joined(separator: " "), phrase: phrase, count: found.mine.count, score: score, isEcho: isEcho))
        }
        // When a longer one is nearly as common, that is the real saying
        let real = sayings.filter { short in
            !sayings.contains { $0.words.count > short.words.count && " \($0.key) ".contains(" \(short.key) ") && Double($0.count) >= 0.7 * Double(short.count) }
        }
        let picked = pick(real.sorted { $0.score != $1.score ? $0.score > $1.score : comesBefore($0.key, $1.key) })
        guard picked.count >= 3 else { return [] }
        return picked.sorted { $0.count != $1.count ? $0.count > $1.count : comesBefore($0.key, $1.key) }.map { .init(text: usualForm($0, small), n: $0.count) }
    }

    // MARK: Finding

    /// The words that are in at least so many of your texts, and in how many.
    private func frequentWords(_ least: Int) -> (words: [UInt32], texts: [Int]) {
        var texts = Array(repeating: 0, count: words.count), latest = Array(repeating: -1, count: words.count)
        for item in own {
            for token in text(item) where token >> 1 > Ledger.unusual {
                let word = Int(wordOf[Int(token >> 1)])
                if latest[word] != item { (latest[word], texts[word]) = (item, texts[word] + 1) }
            }
        }
        let frequent = texts.indices.filter { texts[$0] >= least }
        return (frequent.map(UInt32.init), frequent.map { texts[$0] })
    }

    private func candidates(_ least: Int, _ small: [UInt16]) -> [Phrase: Candidate] {
        /// The numbers of the frequent words of a text, 0 for all others.
        func read(_ item: Int) -> [UInt64] { text(item).map { $0 >> 1 > Ledger.unusual ? UInt64(small[Int(wordOf[Int($0 >> 1)])]) : 0 } }
        var all: [Phrase: Candidate] = [:], shorter: Set<Phrase>?
        for length in 2...4 {
            var level: [Phrase: Candidate] = [:]
            func phrases(_ item: Int, _ found: (Phrase, Int) -> Void) {
                let numbers = read(item)
                guard numbers.count >= length else { return }
                for start in 0...(numbers.count - length) {
                    let part = numbers[start..<(start + length)]
                    guard !part.contains(0) else { continue }
                    let phrase = part.reduce(0) { $0 << 16 | $1 }
                    if let shorter, !shorter.contains(phrase >> 16) { continue }
                    found(phrase, start)
                }
            }
            for item in own {
                let tokens = text(item)
                phrases(item) { phrase, start in
                    var candidate = level[phrase] ?? Candidate()
                    candidate.places += 1
                    if candidate.mine.last != Int32(item) { candidate.mine.append(Int32(item)) }
                    for i in 1..<length { candidate.capitals[i - 1] += Int32(tokens[tokens.startIndex + start + i] & 1) }
                    level[phrase] = candidate
                }
            }
            level = level.filter { $0.value.mine.count >= least }
            if level.isEmpty { break }
            for item in theirs {
                var here = Set<Phrase>()
                phrases(item) { phrase, _ in if level[phrase] != nil { here.insert(phrase) } }
                for phrase in here { level[phrase]!.theirs += 1 }
            }
            shorter = Set(level.keys)
            all.merge(level) { a, _ in a }
        }
        return all
    }

    // MARK: Leaving out

    /// Words that are mostly written with a capital letter in the middle of a sentence: names and places.
    private func properNouns() -> [Bool] {
        var middle = Array(repeating: 0, count: words.count), capital = middle
        for item in counter.all {
            var isAfterWord = false
            for token in counter.ledger.words(of: item.row) {
                if token > 1, isAfterWord {
                    middle[Int(wordOf[Int(token >> 1)])] += 1
                    capital[Int(wordOf[Int(token >> 1)])] += Int(token & 1)
                }
                isAfterWord = token > 1
            }
        }
        return zip(middle, capital).map { $0 >= 3 && Double($1) >= 0.4 * Double($0) }
    }

    private func capitalShare(_ found: Candidate, _ length: Int) -> Double {
        (0..<(length - 1)).reduce(0) { $0 + Double(found.capitals[$1]) / Double(found.places) }
    }

    /// Every word in the name of a person or a group.
    private var names: Set<String> {
        let people = Set(counter.ever.compactMap(\.person)).map { counter.people[$0] }, groups = Set(counter.ever.compactMap(\.group)).map { counter.groups[$0].name }
        let parts = (people + groups).flatMap { $0.lowercased().unicodeScalars.split { !TextRules.isLetter($0) }.filter { $0.count > 1 }.map { String($0) } }
        return Set(parts).subtracting(vocabulary.plain)
    }

    private func isPossible(_ words: [String], _ names: Set<String>) -> Bool {
        if words.contains(where: names.contains) || (words.count == 2 && ["a", "an"].contains(words[0])) { return false }
        if Set(words).count == 1 { return !["no", "ha", "haha", "hi", "hey", "bye", "u", "i", "a", "the", "so", "very"].contains(words[0]) }
        return !vocabulary.badStart.contains(words[0]) && !vocabulary.badEnd.contains(words.last!) && words.contains { !vocabulary.plain.contains($0) }
    }

    /// nil: it is not more yours than theirs, or it bunches up in one chat or one month like a topic does.
    private func score(_ found: Candidate, rarest: Int, isEcho: Bool) -> Double? {
        let a = Double(found.mine.count), b = Double(found.theirs)
        let z = (log((a + 0.5) / Double(own.count)) - log((b + 0.5) / Double(max(received, 1)))) / (1 / (a + 0.5) + 1 / (b + 0.5)).squareRoot()
        guard z >= 1.5 else { return nil }
        var chats: [Int: Int] = [:], months: [Int: Int] = [:], days = Set<Int>(), years = Set<Int>()
        for i in found.mine {
            let item = counter.all[Int(i)], day = Day(number: item.day)
            chats[item.group.map { -1 - $0 } ?? item.person!, default: 0] += 1
            months[day.year * 12 + day.month, default: 0] += 1
            days.insert(item.day)
            years.insert(day.year)
        }
        guard chats.count >= 5, Double(chats.values.max()!) <= 0.7 * a, days.count >= 6, !isLongHistory || years.count >= 3 else { return nil }
        guard months.count >= min(4, monthsWritten), monthsWritten < 4 || Double(months.values.max()!) <= 0.5 * a else { return nil }
        return z * min(1, a / Double(rarest)).squareRoot() * (isEcho ? 1.5 : 1)
    }

    // MARK: Picking

    /// The five best that do not say the same twice.
    private func pick(_ sayings: [Saying]) -> [Saying] {
        /// All ways of saying yes are one habit.
        func stem(_ word: String) -> String {
            if ["yes", "yea", "yeah", "ya", "yep", "yup"].contains(word) { return "yes" }
            return word.count > 3 && word.hasSuffix("s") ? String(word.dropLast()) : word
        }
        var picked: [Saying] = [], used = Set<String>()
        for saying in sayings where picked.count < 5 {
            let telling = saying.words.filter { !vocabulary.plain.contains($0) }, stems = Set((telling.isEmpty ? saying.words : telling).map(stem))
            guard stems.isDisjoint(with: used), !saying.isEcho || picked.count(where: \.isEcho) < 3 else { continue }
            picked.append(saying)
            used.formUnion(stems)
        }
        return picked
    }

    /// The way you type it most often.
    private func usualForm(_ saying: Saying, _ small: [UInt16]) -> String {
        let length = saying.words.count
        var forms: [[UInt32]: Int] = [:]
        for item in own {
            let tokens = Array(text(item))
            guard tokens.count >= length else { continue }
            for start in 0...(tokens.count - length) {
                let part = tokens[start..<(start + length)].map { $0 >> 1 }
                guard !part.contains(where: { $0 <= Ledger.unusual }), part.reduce(0, { $0 << 16 | Phrase(small[Int(wordOf[Int($1)])]) }) == saying.phrase else { continue }
                forms[part, default: 0] += 1
            }
        }
        let typed = forms.map { (text: $0.key.map { counter.ledger.strings[Int($0)] }.joined(separator: " "), count: $0.value) }
        return typed.min { $0.count != $1.count ? $0.count > $1.count : comesBefore($0.text, $1.text) }?.text ?? saying.key
    }
}
