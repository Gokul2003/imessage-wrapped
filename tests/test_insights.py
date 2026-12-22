"""The written insights: the numbers in the sentences, and that groups never turn into relationships.

The thresholds need big numbers of messages, so this is its own, larger history.
"""
import re
from datetime import date, datetime, timedelta

import pytest

from checks import ZONE, table
from conftest import named_run, run_main
from fakemac import ME, FakeMac


def workdays(start, count):
    out = []
    while len(out) < count:
        if start.weekday() < 5:
            out.append(start)
        start += timedelta(days=1)
    return out


@named_run
def insights(folder):
    m = FakeMac()
    ana, ben, cy, nia = (m.saved(f, "Example", "+1202555%04d" % n) for f, n in (("Ana", 101), ("Ben", 102), ("Cy", 103), ("Nia", 104)))
    chats = {p: m.direct(p) for p in (ana, ben, cy, nia)}

    def many(convo, voices, days, count, hour, text="fine by me"):
        """`count` messages on these days, one every 20 seconds or so, voices taking turns."""
        per_day = -(-count // len(days))
        for i in range(count):
            d, k = days[i // per_day], i % per_day
            m.send(convo, voices[i % len(voices)], m.local(d.year, d.month, d.day, hour, k // 3, k % 3 * 20), text)

    # The history goes back further than the years that are compared
    many(chats[ana], (ME, ana), [date(2023, 12, 1)], 2, 10)
    # Came back: 1,100 -> 100 -> 1,000, always at 10 in the morning on working days
    many(chats[ana], (ME, ana), workdays(date(2024, 2, 1), 25), 1050, 10)
    many(chats[ana], (ME, ana), [date(2024, 6, 12)], 50, 10)
    many(chats[ana], (ME, ana), workdays(date(2025, 3, 3), 5), 100, 10)
    many(chats[ana], (ME, ana), workdays(date(2026, 2, 2), 20), 1000, 10)
    # New: 20 -> 1,200, always at two in the night
    many(chats[nia], (ME, nia), [date(2025, 5, 1), date(2025, 5, 2)], 20, 2)
    many(chats[nia], (ME, nia), [date(2026, 3, 9) + timedelta(days=i) for i in range(20)], 1200, 2)
    # Faded: 600 -> 0 -> 10
    many(chats[ben], (ME, ben), [date(2024, 4, 1) + timedelta(days=i) for i in range(10)], 600, 19)
    many(chats[ben], (ME, ben), [date(2026, 4, 1)], 10, 19)
    # Loud in a group, quiet in private: must not become a relationship
    many(chats[cy], (ME, cy), [date(2026, 4, 2)], 8, 19)
    many(m.group("Lake House", [cy, ben]), (ME, cy), [date(2026, 5, 1) + timedelta(days=i) for i in range(20)], 2400, 15)
    # The newest message decides how far every year is compared: until 12 June, 3 pm
    m.send(chats[ana], ME, m.local(2026, 6, 12, 15), "fine by me")
    m.check()
    return run_main(folder, mac=m)


@pytest.fixture(scope="module")
def found(ran):
    run = ran["insights"].ok()
    return {title: text for title, text in run.inputs["insights"]["ai_insights"]}


def numbers(text):
    """Every number in a sentence that is not a year or a clock time."""
    text = re.sub(r"\(comparing[^)]*\)|\b\d+(?:am|pm)\b|\b20\d\d\b", " ", text)
    return [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", text)]


pytestmark = pytest.mark.runs("insights")


def test_new_relationship(found):
    assert numbers(found["Up from 2025: Nia Example"]) == [20, 1200]


def test_comeback_compares_the_same_part_of_each_year(found):
    """'Jan 1-Jun 12 of each year' includes 12 June 2024, although 2024 has one day more before it."""
    text = found["The comeback: Ana Example"]
    assert "Jun 12" in text
    assert numbers(text) == [1100, 100, 1001]


def test_faded(found):
    assert numbers(found["Down from 2024: Ben Example"]) == [600, 10]


def test_late_night(found):
    assert numbers(found["Late at night: Nia Example"]) == [100, 1220, 1220]


def test_working_hours(found):
    assert numbers(found["Nine to six: Ana Example"]) == [100, 2201]


def test_your_own_volume_includes_groups(found):
    """The one insight that is not about a person counts like the headline: direct and group."""
    text = found["You text more than in 2024"]
    sent_2026 = 500 + 600 + 5 + 4 + 1200 + 1
    assert numbers(text)[0] == sent_2026
    assert numbers(text)[1] in (825, 850)                 # 850; 825 if 12 June 2024 is cut off, see the comeback test


def test_group_noise_is_not_a_relationship(found):
    assert not [t for t, text in found.items() if "Cy Example" in t + text]


# -- one insight at a time ------------------------------------------------------------------------------------
# Tables with just the messages that matter, given straight to build_insights.

ANA, BEN, CY, DEE, ELI = "Ana Castellan", "Ben Okoro", "Cy Lindqvist", "Dee Varga", "Eli Marchetti"


def talk(person, first, last, count, mine="fine by me", theirs="fine by me", hour=12, you_after=60, they_after=60, group=None, weekdays=range(7)):
    """`count` messages from day to day, they and you in turns: at `hour`, up to 40 a day."""
    days = [d for d in (first + timedelta(days=i) for i in range((last - first).days + 1)) if d.weekday() in weekdays]
    per_day = max(2, -(-count // len(days)))
    mine = [mine] if isinstance(mine, str) else mine
    rows = []
    for i in range(count):
        d, k = days[i // per_day], i % per_day
        t = datetime(d.year, d.month, d.day, hour, tzinfo=ZONE) + timedelta(seconds=(k + 1) // 2 * you_after + k // 2 * they_after)
        me = i % 2
        rows.append((group, None if group and me else person, me, t, mine[i // 2 % len(mine)] if me else theirs))
    return rows


def told(monkeypatch, *rows, year=2026, year_mode=False, now="2026-06-15T12:00:00-05:00"):
    from analysis.insights import build_insights
    monkeypatch.setenv("WRAPPED_NOW", now)
    df = table([r for part in rows for r in part])
    if year_mode:
        df = df[df["year"] <= year]
    notes, window = build_insights(df[~df["is_group"]], df, year, year_mode)
    return dict(notes["ai_insights"]), window


OLD = talk(CY, date(2019, 1, 2), date(2019, 1, 20), 40)              # makes every compared year a covered one


def test_a_history_that_begins_this_year_has_nothing_to_compare(monkeypatch):
    """A new Mac, or 'keep messages for one year': the years before are unknown, not silent."""
    found, window = told(monkeypatch, talk(ANA, date(2026, 2, 1), date(2026, 6, 10), 1400))
    assert not [t for t in found if re.search("Up from|[Cc]omeback|Down from|text more", t)], found
    assert (window["start_year"], window["end_year"]) == (2026, 2026)


def test_a_history_that_begins_in_the_middle_of_the_first_year(monkeypatch):
    """Steady texting since 1 June 2024 is not '1079% more than in 2024'. 2025 is complete and can be compared."""
    rows = talk(ANA, date(2024, 6, 1), date(2026, 6, 14), 7430), talk(BEN, date(2026, 1, 5), date(2026, 5, 30), 1200), \
        talk(DEE, date(2024, 6, 2), date(2024, 6, 10), 900)
    found, window = told(monkeypatch, *rows)
    assert not [t for t in found if re.search("Up from 2025: " + ANA + "|[Cc]omeback|Down from|text more", t)], found
    assert numbers(found["Up from 2025: " + BEN]) == [0, 1200]
    assert (window["start_year"], window["end_year"]) == (2024, 2026)
    # The same with a history that is long enough
    found, _ = told(monkeypatch, *rows, OLD)
    assert "You text more than in 2024" in found and "Down from 2024: " + DEE in found


@pytest.mark.parametrize("first,compared", [(date(2025, 1, 9), True), (date(2025, 1, 20), False)])
def test_a_quiet_start_of_january_is_still_a_whole_year(monkeypatch, first, compared):
    found, _ = told(monkeypatch, talk(ANA, first, date(2025, 12, 30), 400), talk(BEN, date(2026, 1, 5), date(2026, 5, 30), 1200))
    assert ("Up from 2025: " + BEN in found) is compared


def test_a_finished_year_is_not_so_far(monkeypatch):
    """On 5 January, with the last message on 30 December, 2025 is over."""
    rows = OLD, talk(ANA, date(2024, 1, 2), date(2024, 12, 31), 600), talk(ANA, date(2025, 1, 2), date(2025, 12, 30), 1800)
    found, window = told(monkeypatch, *rows, year=2025, year_mode=True, now="2026-01-05T12:00:00-06:00")
    text = found["Up from 2024: " + ANA]
    assert "so far" not in text and "comparing" not in text and numbers(text) == [600, 1800]
    assert (window["ytd"], window["through"], window["start_year"]) == (False, None, 2025)


def test_a_year_in_progress_is_compared_up_to_today(monkeypatch):
    rows = OLD, talk(ANA, date(2025, 1, 1), date(2025, 12, 31), 730), talk(ANA, date(2026, 1, 1), date(2026, 4, 10), 1500)
    found, window = told(monkeypatch, *rows)
    text = found["Up from 2025: " + ANA]
    assert "2026 so far" in text and "comparing Jan 1–Apr 10 of each year" in text
    assert numbers(text) == [200, 1500]                                    # 100 days of 2025, two a day
    assert (window["ytd"], window["through"]) == (True, "Jan 1–Apr 10")


def test_an_old_copy_that_ends_in_the_middle_of_a_year(monkeypatch):
    """Not in progress any more, but only the same months can be compared."""
    rows = OLD, talk(ANA, date(2024, 1, 1), date(2024, 12, 30), 730), talk(ANA, date(2025, 1, 1), date(2025, 4, 10), 1500)
    found, window = told(monkeypatch, *rows, year=2025)
    text = found["Up from 2024: " + ANA]
    assert "so far" not in text and "Jan 1–Apr 10" in text and window["ytd"]


def test_who_answers_faster(monkeypatch):
    days = date(2026, 1, 5), date(2026, 5, 30)
    found, _ = told(monkeypatch, OLD, talk(ANA, *days, 4000, you_after=20, they_after=120), talk(BEN, *days, 4000, you_after=150, they_after=30),
                    talk(CY, *days, 4000))
    assert found["You answer faster: " + ANA].startswith("You typically reply in 20 sec, they take 2 min") and "6.0x" in found["You answer faster: " + ANA]
    assert found["They answer faster: " + BEN].startswith("They typically reply in 30 sec, you take 2 min") and "5.0x" in found["They answer faster: " + BEN]


def test_night_is_midnight_to_four(monkeypatch):
    days = date(2026, 1, 5), date(2026, 5, 30)
    found, _ = told(monkeypatch, OLD, talk(ANA, *days, 100, hour=3), talk(ANA, *days, 300, hour=12), talk(BEN, *days, 400, hour=4))
    assert numbers(found["Late at night: " + ANA]) == [25, 100, 400]
    assert not [t for t in found if BEN in t and "Night" in t]


def test_working_hours_are_nine_to_six_on_weekdays(monkeypatch):
    days = date(2026, 1, 5), date(2026, 5, 30)
    found, _ = told(monkeypatch, OLD, talk(ANA, *days, 640, hour=17, weekdays=range(5)), talk(ANA, *days, 160, hour=18, weekdays=range(5)),
                    talk(BEN, *days, 800, hour=20, weekdays=range(5)), talk(DEE, *days, 800, hour=12, weekdays=(5, 6)))
    assert {t: numbers(v) for t, v in found.items() if t.startswith("Nine")} == {"Nine to six: " + ANA: [80, 800]}


def test_steady_and_brief(monkeypatch):
    rows = [talk(ANA, date(y, 1, 5), date(y, 5, 30), n) for y, n in zip(range(2021, 2027), (100, 100, 100, 100, 100, 120))]
    rows += [talk(BEN, date(2023, 2, 1), date(2023, 8, 30), 900), talk(BEN, date(2024, 2, 1), date(2024, 3, 1), 100)]
    found, _ = told(monkeypatch, *rows)
    assert numbers(found["Consistent: " + ANA])[:1] == [620] and "each of 6 years. Peak year (2026) was only 19%" in found["Consistent: " + ANA]
    assert "90% of your 1,000 messages were in 2023 (900 that year)" in found["Burst: " + BEN]


DAYS = date(2026, 1, 5), date(2026, 5, 30)


def test_few_questions_means_fewer_than_usual(monkeypatch):
    """The usual rate is the one of the question chart: all your texts, in groups too."""
    asking = ["are we there?", "fine by me"]
    found, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine=["fine by me"] * 19 + ["why?"]), talk(BEN, *DAYS, 600, mine=asking),
                    talk(CY, *DAYS, 1200, mine="who drives?", group="Lake House"))
    # 15 of 300, 150 of 300 and 600 of 600; the 20 old ones are outside the three years
    text = found["Few questions"]
    assert "With %s (5%% questions), you rarely" % ANA in text and BEN not in text and "overall rate is 64%" in text


def test_somebody_you_only_ask_questions_is_not_somebody_you_rarely_ask(monkeypatch):
    found, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine="would you like to come along to the lake with all of us on Saturday morning?"))
    assert "Few questions" not in found and not [t for t in found if t.startswith("Shortest texts")]


def test_rapid_fire_is_short_and_shorter_than_usual(monkeypatch):
    long = "we could take the early train and be at the lake before everybody else gets there"
    found, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine=["ok", "yes!"]), talk(BEN, *DAYS, 600, mine=long))
    assert numbers(found["Shortest texts: " + ANA]) == [3, 300]
    alone, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine=["ok", "yes!"]))
    assert not [t for t in alone if t.startswith("Shortest texts")], "everybody gets short texts"


def test_whose_life_you_talk_about(monkeypatch):
    found, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine=["I told my boss that I quit", "did you hear"]),
                    talk(BEN, *DAYS, 600, mine=["how did your exam go, did you sleep, are you ok", "I hope so"]))
    assert "3.0x as often as 'you/u/your'" in found["More I than you: " + ANA]
    assert "3.0x as often as 'I/me/my'" in found["More you than I: " + BEN]


def test_only_people_who_reach_the_limit_are_listed(monkeypatch):
    """The lists name up to three people; somebody with none of the words is not one of them."""
    found, _ = told(monkeypatch, OLD, talk(ANA, *DAYS, 600, mine=["I am worried and sad", "what should I wear"]),
                    talk(BEN, *DAYS, 600, mine=["I think our idea can work", "we love our garden"]), talk(DEE, *DAYS, 600, mine="I am fine"))
    assert found["Who you ask"].split(": ")[1] == ANA + "."
    assert found["Talking ideas"].split(": ")[1] == BEN + "."
    assert found["Saying we"].split(": ")[1] == BEN + "."
