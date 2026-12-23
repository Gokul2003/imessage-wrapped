// Draws the cards of a story as pictures, on the Mac and without a simulator. Started by render_cards.sh.
import AppKit
import SwiftUI

@main
struct RenderCards {
    /// Screen and safe area, in points. The last one is a foldable that is closed: the card is only a part of its screen.
    static let phones: [(name: String, size: CGSize, safe: EdgeInsets)] = [
        ("pro", CGSize(width: 402, height: 874), EdgeInsets(top: 62, leading: 0, bottom: 34, trailing: 0)),
        ("se", CGSize(width: 375, height: 667), EdgeInsets()),
        ("max", CGSize(width: 440, height: 956), EdgeInsets(top: 62, leading: 0, bottom: 34, trailing: 0)),
        ("duo", CGSize(width: 466, height: 678), EdgeInsets(top: 0, leading: 0, bottom: 34, trailing: 84)),
    ]

    @MainActor
    static func main() throws {
        func option(_ name: String) -> String? {
            CommandLine.arguments.firstIndex(of: "--" + name).map { CommandLine.arguments[$0 + 1] }
        }
        func list(_ name: String) -> [String]? { option(name)?.split(separator: ",").map(String.init) }
        let story = try StoryJSON.decode(Data(contentsOf: URL(fileURLWithPath: option("story")!)))
        let folder = URL(fileURLWithPath: option("to")!)
        let wanted = list("phones") ?? ["pro"], cards = list("cards")
        // No times: only the final state
        let times = list("times")?.compactMap(Double.init) ?? [.infinity]
        let deck = Deck(story)
        for phone in phones where wanted.contains(phone.name) {
            let free = CGSize(width: phone.size.width - phone.safe.trailing, height: phone.size.height - phone.safe.top - phone.safe.bottom)
            let stage = Stage(screen: free, safe: phone.safe)
            for (i, card) in deck.cards.enumerated() where cards?.contains(card.id.rawValue) ?? true {
                let player = StoryPlayer(deck.cards.map(\.look), at: i, isStill: true)
                for time in times {
                    let view = card.view
                        .frame(width: stage.space.size.width, height: stage.space.size.height)
                        .background(card.look.paper)
                        .foregroundStyle(card.look.ink)
                        .overlay(alignment: .top) {
                            StoryHeader(player: player, tag: story.periodLabel ?? "", ink: card.look.ink, top: stage.space.top - Stage.header) { EmptyView() }
                        }
                        .clipped()
                        .environment(\.space, stage.space)
                        .environment(\.cardTime, time)
                        .environment(player)
                        .environment(TouchGate())
                    let renderer = ImageRenderer(content: view)
                    renderer.scale = CGFloat(Double(option("scale") ?? "2")!)
                    guard let image = renderer.cgImage else { fatalError("could not draw \(card.id)") }
                    let moment = time.isFinite ? "-" + String(format: "%05.2f", time) : ""
                    let file = folder.appendingPathComponent("\(phone.name)-\(String(format: "%02d", i + 1))-\(card.id.rawValue)\(moment).png")
                    try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(to: file)
                }
            }
        }
    }
}
