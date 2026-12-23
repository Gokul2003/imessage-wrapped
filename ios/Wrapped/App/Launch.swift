import Foundation

/// Switches for tests and screenshots, given as launch arguments: `-screen example -card clock -still YES`.
enum Launch {
    enum Screen: String { case welcome, example, connect }

    /// Everything stands still in its final place, and no card moves on by itself.
    static let isStill = UserDefaults.standard.bool(forKey: "still")
    /// What to open, whatever is on the phone.
    static let screen = UserDefaults.standard.string(forKey: "screen").flatMap(Screen.init(rawValue:))
    /// The step of `-screen connect` to show, without a Mac: looking, number, arrived, off, lost, refused, version, unreadable, full, choosing.
    @MainActor static let step: Connector.Step? = switch UserDefaults.standard.string(forKey: "step") {
    case "looking": .looking
    case "choosing": .choosing(["Ana’s MacBook Air", "Mac mini"])
    case "number": .number("481205", mac: "Ana’s MacBook Air")
    case "arrived": .arrived
    case "off": .failed(.localNetworkIsOff)
    case "lost": .failed(.lost)
    case "refused": .failed(.refused)
    case "version": .failed(.otherVersion)
    case "unreadable": .failed(.unreadable)
    case "full": .failed(.notSaved)
    default: nil
    }
    /// The card to open first.
    static let card = UserDefaults.standard.string(forKey: "card").flatMap(CardID.init(rawValue:))
}
