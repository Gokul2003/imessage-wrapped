import Foundation

/// Switches for tests and screenshots, given as launch arguments: `-screen example -card clock -still YES`.
enum Launch {
    enum Screen: String { case welcome, example, connect, reading }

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
    /// The step of `-screen reading` to show, without a shortcut: add, allow, asking, reading, early, ready, stopped, quiet, old, missing, full, nothing.
    static let start: ReadingView.Start? = switch UserDefaults.standard.string(forKey: "step") {
    case "add": .add
    case "allow": .allow
    default: nil
    }
    @MainActor static let reading: Reading? = {
        guard screen == .reading, let step = UserDefaults.standard.string(forKey: "step") else { return nil }
        let day = 86_400.0
        return switch step {
        case "asking": Reading(.asking)
        case "reading": Reading(.reading, count: 3184, reached: .now - 24 * day)
        case "early": Reading(.reading, count: 12_480, reached: .now - 110 * day, secondsLeft: 700)
        case "stopped": Reading(.stopped, count: 12_480, reached: .now - 110 * day)
        case "quiet": Reading(.stopped)
        case "old": Reading(.failed(.oldShortcut))
        case "missing": Reading(.failed(.notStarted))
        case "full": Reading(.failed(.notSaved), count: 12_480, reached: .now - 110 * day)
        case "nothing": Reading(.failed(.nothing))
        default: Reading(.idle)
        }
    }()
    /// The card to open first.
    static let card = UserDefaults.standard.string(forKey: "card").flatMap(CardID.init(rawValue:))
}
