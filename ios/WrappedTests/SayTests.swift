import Foundation
import Testing
@testable import Wrapped

/// The words on the cards, the same as on the web page (story/words.py).
struct SayTests {
    @Test func numbers() {
        #expect(Say.int(1204) == "1,204" && Say.int(38.5) == "38" && Say.int(39.5) == "40")
        #expect(Say.count(1, "message") == "1 message" && Say.count(1204, "message") == "1,204 messages")
        #expect(Say.count(2, "person", "people") == "2 people")
        #expect(Say.tenth(2) == "2" && Say.tenth(13.94) == "13.9")
        #expect([980, 1234, 14_000, 3_000_000].map(Say.compact) == ["980", "1.2k", "14k", "3M"])
        #expect(Say.percent(0.36) == "36%" && Say.percent(0.048) == "4.8%")
        #expect([0, 0.004, 0.5, 0.996, 1].map(Say.roundPercent) == ["0%", "under 1%", "50%", "over 99%", "100%"])
    }

    @Test func times() {
        #expect([0, 9, 12, 21, 24].map(Say.hourText) == ["12 AM", "9 AM", "12 PM", "9 PM", "12 AM"])
        #expect([0.2, 22, 150, 3000, 5400, 200_000].map(Say.spanWords) == ["1 second", "22 seconds", "2.5 minutes", "50 minutes", "1.5 hours", "2 days"])
        #expect(Say.spanWords(3600 * 2) == "2 hours" && Say.spanWords(1) == "1 second")
    }

    @Test func dates() {
        let day = Day(2026, 12, 20)
        #expect(Say.monthDay(day) == "Dec 20" && Say.month(day) == "Dec 2026" && Say.date(day) == "Dec 20, 2026" && Say.weekday(day) == "Sunday")
    }

    @Test func periods() {
        var story = Story()
        #expect(story.when == "" && story.span == nil)
        (story.periodLabel, story.firstDate, story.lastDate) = ("2026", Day(2026, 1, 1), Day(2026, 12, 20))
        #expect(story.when == "in 2026" && story.span == "Jan 1 to Dec 20")
        (story.partial, story.through) = (true, "Dec 20")
        #expect(story.when == "in 2026, through Dec 20")
        (story.startsLate, story.firstDate) = (true, Day(2026, 5, 3))
        #expect(story.when == "from May 3 to Dec 20, 2026")
        (story.mode, story.firstDate) = (.all, Day(2018, 3, 2))
        #expect(story.when == "Mar 2018 to Dec 20, 2026" && story.span == "Mar 2018 to Dec 20, 2026")
    }
}
