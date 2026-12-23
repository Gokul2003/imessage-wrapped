import XCTest

/// The story in the hands of a person. Every card is an element called "card-<id>", and only the one on top can be found.
@MainActor
final class StoryFlowTests: XCTestCase {
    private let app = XCUIApplication()

    override func setUp() async throws { continueAfterFailure = false }

    private func open(_ arguments: String...) {
        app.launchArguments = arguments
        app.launch()
    }

    private func card(_ id: String) -> XCUIElement { app.descendants(matching: .any)["card-\(id)"] }

    private func expect(_ id: String, within seconds: TimeInterval = 5, _ message: String = "", line: UInt = #line) {
        XCTAssertTrue(card(id).waitForExistence(timeout: seconds), "\(id) is not on the screen. \(message)", line: line)
    }

    private func point(_ x: CGFloat, _ y: CGFloat = 0.6) -> XCUICoordinate { app.coordinate(withNormalizedOffset: CGVector(dx: x, dy: y)) }

    func testTheExampleOpensFromTheFirstScreenAndCloses() {
        open("-screen", "welcome", "-still", "YES")
        app.buttons["See an example first"].tap()
        expect("intro", within: 10)
        app.buttons["Close the example"].tap()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 5))
    }

    func testTapsAndSwipesGoBothWays() {
        open("-screen", "example", "-still", "YES")
        expect("intro", within: 10)
        point(0.8).tap()
        expect("total", "after a tap on the right")
        point(0.1).tap()
        expect("intro", "after a tap on the left")
        point(0.1).tap()
        expect("total", "on the first card a tap on the left goes on too")
        app.swipeLeft()
        expect("split", "after a swipe to the left")
        app.swipeRight()
        expect("total", "after a swipe to the right")
    }

    func testEveryCardComesInOrder() {
        open("-screen", "example", "-still", "YES")
        let all = ["intro", "total", "split", "guess", "numberone", "topfive", "months", "newcomer", "streak", "groups", "busiest", "clock", "reply",
                   "emoji", "phrases", "persona", "summary"]
        for id in all {
            expect(id, within: 10)
            // High up on the right there is no button on any card
            if id != all.last { point(0.95, 0.16).tap() }
        }
        point(0.95, 0.16).tap()
        expect("summary", "the last card stays")
    }

    func testTheQuestionWaitsForAnAnswerAndThenGoesOn() {
        for (name, verdict) in [("Ana Castellan", "Yes! You know your own thumbs."), ("Zoë Müller", "Nope. Good guess, though. The answer’s next.")] {
            open("-screen", "example", "-card", "guess")
            expect("guess", within: 10)
            XCTAssertFalse(card("numberone").waitForExistence(timeout: 5), "it did not wait for an answer")
            app.buttons[name].tap()
            XCTAssertTrue(app.descendants(matching: .any)[verdict].waitForExistence(timeout: 3), "no verdict for \(name)")
            expect("numberone", within: 10, "it did not go on after \(name)")
        }
    }

    func testHoldingStopsTheStoryAndLettingGoContinuesIt() {
        open("-screen", "example", "-card", "total")
        expect("total", within: 10)
        // A card stays for 8 seconds
        point(0.5).press(forDuration: 10)
        expect("total", "it moved on although a finger held it")
        expect("split", within: 12, "it did not go on by itself")
    }

    func testPause() {
        open("-screen", "example", "-card", "total")
        expect("total", within: 10)
        app.buttons["Pause"].tap()
        XCTAssertFalse(card("split").waitForExistence(timeout: 10), "it moved on although it was paused")
        app.buttons["Play"].tap()
        expect("split", within: 12)
    }

    func testTheScreensOfTheConnection() {
        for (step, button) in [("looking", "First time? Set up your Mac"), ("choosing", "Mac mini"), ("off", "Open Settings"), ("lost", "Try again"),
                               ("refused", "Try again"), ("version", "Try again"), ("unreadable", "Try again"), ("full", "Try again")] {
            open("-screen", "connect", "-step", step)
            XCTAssertTrue(app.buttons[button].waitForExistence(timeout: 10), step)
            XCTAssertTrue(app.buttons[button].isHittable && app.buttons["Back"].isHittable, step)
        }
        app.buttons["Back"].tap()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 5))
    }

    func testTheScreensOfTheIPhoneAlone() {
        for (step, buttons) in [("add", ["Open it", "I have it already"]), ("allow", ["Start", "Add the shortcut again"]), ("asking", []),
                                ("reading", ["Tell me when it’s ready"]), ("early", ["Play it so far", "Tell me when it’s ready"]),
                                ("stopped", ["Go on", "Add the shortcut again"]), ("quiet", ["Start again", "Add the shortcut again"]),
                                ("old", ["Add the shortcut"]), ("missing", ["Add the shortcut", "Try again"]), ("full", ["Go on"]), ("nothing", ["Try again"])] {
            open("-screen", "reading", "-step", step)
            for button in ["Back"] + buttons {
                XCTAssertTrue(app.buttons[button].waitForExistence(timeout: 10) && app.buttons[button].isHittable, "\(button) in \(step)")
            }
        }
        open("-screen", "reading", "-step", "add")
        app.buttons["I have it already"].tap()
        XCTAssertTrue(app.buttons["Start"].waitForExistence(timeout: 5))
        app.buttons["Back"].tap()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 5))
    }

    func testSettingUpTheMac() {
        open("-screen", "connect", "-step", "looking")
        app.buttons["First time? Set up your Mac"].tap()
        XCTAssertTrue(app.buttons["Copy"].waitForExistence(timeout: 5))
        app.buttons["Copy"].tap()
        XCTAssertTrue(app.buttons["Copied. Now paste on your Mac"].waitForExistence(timeout: 5))
    }

    /// VoiceOver goes to every new card, says what it shows, and nothing moves on before it is done.
    func testVoiceOverFollowsTheStory() throws {
        guard #available(iOS 27.0, *) else { throw XCTSkip("Tests can listen to VoiceOver from iOS 27 on") }
        let voiceOver = XCUIDevice.shared.voiceOverService
        try voiceOver.enable()
        defer { try? voiceOver.disable() }
        func hears(_ words: String) {
            var speech = ""
            for _ in 0..<20 {
                speech = (try? voiceOver.currentSpeech().utterance) ?? speech
                if speech.localizedCaseInsensitiveContains(words) { return }
                usleep(300_000)
            }
            XCTFail("VoiceOver says “\(speech)” and not “\(words)”")
        }
        open("-screen", "example", "-card", "total")
        hears("24,733 messages")
        XCTAssertFalse(card("split").waitForExistence(timeout: 10), "it moved on in the middle of a sentence")
        app.buttons["Next card"].doubleTap()
        hears("Almost exactly even")
        app.buttons["Next card"].doubleTap()
        hears("Who’s your number one")
        app.buttons["Ana Castellan"].doubleTap()
        XCTAssertTrue(app.descendants(matching: .any)["Yes! You know your own thumbs."].waitForExistence(timeout: 3))
        app.buttons["Next card"].doubleTap()
        hears("Your number one is Ana Castellan")
    }

    /// With the largest text that can be set, not everything fits on one screen. It scrolls then, and no button is lost.
    func testTheFirstScreensWorkWithTheLargestText() {
        let largest = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXXXL", "-still", "YES"]
        for (screen, button) in [(["-screen", "connect", "-step", "lost"], "Try again"), (["-screen", "connect", "-step", "looking"], "First time? Set up your Mac"),
                                 (["-screen", "reading", "-step", "add"], "I have it already"), (["-screen", "reading", "-step", "early"], "Play it so far"),
                                 (["-screen", "welcome"], "See an example first")] {
            app.launchArguments = screen + largest
            app.launch()
            XCTAssertTrue(app.buttons[button].waitForExistence(timeout: 10), button)
            for _ in 0..<5 where !app.buttons[button].isHittable { app.swipeUp() }
            XCTAssertTrue(app.buttons[button].isHittable, "\(button) cannot be reached")
        }
        app.buttons["See an example first"].tap()
        expect("intro", within: 10)
    }

    /// The card stands beside the camera and the clock, closed and open, and goes on where it was when the phone is opened.
    func testAPhoneThatFolds() throws {
        #if compiler(>=6.4.4)
        guard #available(iOS 27.0, *), let hinge = XCUIDevice.shared.hinge else { throw XCTSkip("Only on a phone that folds") }
        defer { hinge.angle = 0 }
        hinge.angle = 0
        open("-screen", "example", "-card", "numberone", "-still", "YES")
        expect("numberone", within: 10)
        for angle in [0, Double.pi] {
            hinge.angle = angle
            sleep(3)
            expect("numberone", "angle \(angle)")
            let picture = XCTAttachment(screenshot: app.screenshot())
            picture.name = angle == 0 ? "closed" : "open"
            picture.lifetime = .keepAlways
            add(picture)
            let place = card("numberone").frame, close = app.buttons["Close the example"]
            XCTAssertGreaterThan(place.height, place.width * 1.5, "the card has the shape of a phone")
            XCTAssertTrue(close.isHittable && place.contains(close.frame), "the buttons are on the card: \(close.frame) in \(place)")
        }
        app.buttons["Close the example"].tap()
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 5))
        #else
        throw XCTSkip("Tests can fold a phone from Xcode 27.3 on")
        #endif
    }

    /// Contrast, sizes of buttons, missing labels. The cards of the story have a spoken description and are not part of this, and
    /// neither is the size of text: the big type is made to fill the width.
    func testTheFirstScreensAreAccessible() throws {
        open("-screen", "welcome", "-still", "YES")
        XCTAssertTrue(app.buttons["Make my Wrapped"].waitForExistence(timeout: 10))
        try audit("welcome")
        continueAfterFailure = true
        for step in ["looking", "number", "lost"] {
            open("-screen", "connect", "-step", step, "-still", "YES")
            XCTAssertTrue(app.buttons["Back"].waitForExistence(timeout: 10))
            try audit(step)
        }
    }

    private func audit(_ screen: String) throws {
        var problems: [String] = []
        try app.performAccessibilityAudit(for: .all.subtracting([.dynamicType, .textClipped])) { issue in
            problems.append("\(issue.compactDescription): \(issue.element?.label ?? "?") \(issue.element?.frame ?? .zero)")
            return true
        }
        XCTAssertEqual(problems, [], screen)
    }
}
