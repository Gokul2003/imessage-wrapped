import XCTest

/// The whole way from the Mac to the story, and out again. It needs the other half: start it with ios/Tools/try_handoff.py.
final class HandoffTests: XCTestCase {
    @MainActor
    func testTheStoryComesOverAndCanBeDeleted() throws {
        guard let file = ProcessInfo.processInfo.environment["WRAPPED_NUMBER_FILE"] else {
            throw XCTSkip("Start this with ios/Tools/try_handoff.py")
        }
        let app = XCUIApplication()
        app.launchArguments = ["-screen", "welcome"]
        app.launch()
        app.buttons["Got a Mac? That’s faster"].tap()
        let number = app.descendants(matching: .any)["number"]
        XCTAssertTrue(number.waitForExistence(timeout: 30))
        try XCTUnwrap(number.value as? String).write(toFile: file, atomically: true, encoding: .utf8)
        let first = app.descendants(matching: .any)["card-intro"]
        XCTAssertTrue(first.waitForExistence(timeout: 20))

        // It is on the phone now: the app opens straight into it
        app.launchArguments = []
        app.launch()
        XCTAssertTrue(first.waitForExistence(timeout: 10))
        app.buttons["Menu"].tap()
        app.buttons["Delete from this iPhone"].firstMatch.tap()
        app.buttons["Delete"].firstMatch.tap()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 5))
        app.launch()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 10))
    }
}
