import SwiftUI

/// The cards in the order they are told. A card that has nothing to show is left out.
enum CardID: String, CaseIterable, Sendable {
    case intro, total, split, guess, numberone, topfive, months, newcomer, streak, groups, busiest, clock, reply, emoji, phrases, persona, summary
}

/// How a card looks and behaves in the player.
struct CardLook {
    var paper: Color
    var ink: Color
    var seconds = 8.0
    /// It stays until something on it is tapped.
    var waits = false
    /// It has buttons, so VoiceOver has to go into it.
    var isInteractive = false
}

/// One full-screen card. It reads its place from `\.space`, and plays its entrance when it appears.
@MainActor
protocol StoryCard: View {
    /// nil when the story has nothing for this card.
    init?(_ story: Story)
    static var look: CardLook { get }
    /// The whole card in a sentence, for VoiceOver.
    var label: String { get }
}

@MainActor
struct Deck {
    struct Card: Identifiable {
        let id: CardID
        let look: CardLook
        let label: String
        let view: AnyView
    }

    let story: Story
    let cards: [Card]

    init(_ story: Story) {
        self.story = story
        cards = CardID.allCases.compactMap { Self.make($0, story) }
    }

    func index(of id: CardID) -> Int? { cards.firstIndex { $0.id == id } }

    private static func make(_ id: CardID, _ story: Story) -> Card? {
        switch id {
        case .intro: card(id, IntroCard(story))
        case .total: card(id, TotalCard(story))
        case .split: card(id, SplitCard(story))
        case .guess: card(id, GuessCard(story))
        case .numberone: card(id, NumberOneCard(story))
        case .topfive: card(id, TopFiveCard(story))
        case .months: card(id, MonthsCard(story))
        case .newcomer: card(id, NewcomerCard(story))
        case .streak: card(id, StreakCard(story))
        case .groups: card(id, GroupsCard(story))
        case .busiest: card(id, BusiestCard(story))
        case .clock: card(id, ClockCard(story))
        case .reply: card(id, ReplyCard(story))
        case .emoji: card(id, EmojiCard(story))
        case .phrases: card(id, PhrasesCard(story))
        case .persona: card(id, PersonaCard(story))
        case .summary: card(id, SummaryCard(story))
        }
    }

    private static func card<V: StoryCard>(_ id: CardID, _ view: V?) -> Card? {
        view.map { Card(id: id, look: V.look, label: $0.label, view: AnyView($0)) }
    }
}
