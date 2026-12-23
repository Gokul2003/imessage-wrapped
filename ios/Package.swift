// swift-tools-version: 6.2
// Only for tests that need no iPhone and no simulator: swift test --package-path ios
// The app itself is Wrapped.xcodeproj. What is left out here needs iOS.
import PackageDescription

let package = Package(
    name: "Wrapped",
    platforms: [.macOS(.v26)],
    targets: [
        .target(name: "Wrapped", path: "Wrapped", exclude: [
            "Resources", "App/Launch.swift", "App/RootView.swift", "App/Screen.swift", "App/WelcomeView.swift", "App/WrappedApp.swift",
            "Connect/Connector.swift", "Connect/ConnectView.swift", "Player/StoryView.swift", "Reading/ReadingView.swift", "Reading/Steps.swift",
        ]),
        .testTarget(name: "WrappedTests", dependencies: ["Wrapped"], path: "WrappedTests", exclude: ["Histories.deflate"]),
    ]
)
