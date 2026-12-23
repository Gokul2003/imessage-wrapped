import AppIntents
import Foundation

// The five steps of the shortcut that this app does itself, in the order in which they come. The shortcut on the phone names them and
// their parameters, so none of these names may ever change. A new parameter has to be optional.

struct StartReading: AppIntent {
    static let title: LocalizedStringResource = "Start Reading"
    static let description = IntentDescription("Begins to count the messages of the year, or goes on with it.")
    /// The app comes to the front, so that it can say what to do while iOS asks its questions.
    static let supportedModes: IntentModes = .foreground(.immediate)
    @Parameter(title: "Version") var version: String

    @MainActor func perform() async throws -> some IntentResult & ReturnsValue<String> {
        .result(value: await Reading.shared.begin(version: version))
    }
}

struct NextPart: AppIntent {
    static let title: LocalizedStringResource = "Next Part"
    static let description = IntentDescription("Decides what to look for next, or that everything is there.")
    static let supportedModes: IntentModes = .background
    @Parameter(title: "Run") var run: String

    @MainActor func perform() async throws -> some IntentResult & ReturnsValue<String> {
        await KeepPart.deleteTraces()
        return .result(value: await Reading.shared.next(run: run).rawValue)
    }
}

struct PartStart: AppIntent {
    static let title: LocalizedStringResource = "Start of Part"
    static let description = IntentDescription("The time after which to look for messages.")
    static let supportedModes: IntentModes = .background

    @MainActor func perform() async throws -> some IntentResult & ReturnsValue<Date> { .result(value: Reading.shared.asked.lowerBound) }
}

struct PartEnd: AppIntent {
    static let title: LocalizedStringResource = "End of Part"
    static let description = IntentDescription("The time before which to look for messages.")
    static let supportedModes: IntentModes = .background

    @MainActor func perform() async throws -> some IntentResult & ReturnsValue<Date> { .result(value: Reading.shared.asked.upperBound) }
}

struct KeepPart: AppIntent {
    static let title: LocalizedStringResource = "Keep Part"
    static let description = IntentDescription("Counts the messages that were found. Nothing leaves this iPhone.")
    static let supportedModes: IntentModes = .background
    @Parameter(title: "Run") var run: String
    @Parameter(title: "Count") var count: Int
    // Optional, or iOS would ask for a text whenever one is empty
    @Parameter(title: "Dates") var dates: String?
    @Parameter(title: "People") var people: String?
    @Parameter(title: "Chats") var chats: String?
    @Parameter(title: "Texts") var texts: String?
    @Parameter(title: "Kinds") var kinds: String?
    @Parameter(title: "Messages") var rows: String?

    @MainActor func perform() async throws -> some IntentResult {
        await Reading.shared.take(Handover(count: count, dates: dates ?? "", people: people ?? "", chats: chats ?? "", texts: texts ?? "",
                                           kinds: kinds ?? "", rows: rows ?? ""), run: run)
        return .result()
    }

    /// iOS writes down what an app was given by a shortcut, and keeps that for a while. It would be a second copy of all the messages.
    static func deleteTraces() async {
        _ = try? await IntentDonationManager.shared.deleteDonations(matching: .intentType(KeepPart.self))
    }
}
