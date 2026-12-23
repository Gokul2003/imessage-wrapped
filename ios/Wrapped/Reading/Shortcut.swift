import Foundation

/// The shortcut that hands the messages over. ios/Tools/make_shortcut.py makes it.
enum Shortcut {
    /// Apple's app finds it by this name, and iOS puts it into its questions: Allow “Count my texts” to share 150 messages with “Wrapped”?
    /// It must stay the same: with another one everybody would have to add it again.
    static let name = "Count my texts"
    /// The one in ios/Tools/make_shortcut.py. A newer app may still understand an older shortcut.
    static let version = "1"

    /// Whether it ran before on this phone.
    static var isAdded: Bool {
        get { UserDefaults.standard.bool(forKey: "hasShortcut") }
        set { UserDefaults.standard.set(newValue, forKey: "hasShortcut") }
    }

    /// Apple's page with the button "Add Shortcut".
    static let link: URL? = nil
    /// The same as a file in the app, when there is no link.
    static let file = Bundle.main.url(forResource: name, withExtension: "shortcut")

    static let start: URL = {
        var url = URLComponents(string: "shortcuts://x-callback-url/run-shortcut")!
        url.queryItems = [.init(name: "name", value: name), .init(name: "x-error", value: "\(scheme)://shortcut-failed")]
        return url.url!
    }()

    /// iOS opens the app with this when the shortcut could not run.
    static let scheme = "wrapped-story"
}
