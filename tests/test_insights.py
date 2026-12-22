"""The written insights: the numbers in the sentences, and that groups never turn into relationships.

The thresholds need big numbers of messages, so this is its own, larger history.
"""
import re
from datetime import date, timedelta

import pytest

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
    assert numbers(found["New Major Relationship: Nia Example"]) == [20, 1200]


def test_comeback_compares_the_same_part_of_each_year(found):
    """'Jan 1-Jun 12 of each year' includes 12 June 2024, although 2024 has one day more before it."""
    text = found["The Comeback: Ana Example"]
    assert "Jun 12" in text
    assert numbers(text) == [1100, 100, 1001]


def test_faded(found):
    assert numbers(found["Faded Connection: Ben Example"]) == [600, 10]


def test_late_night(found):
    assert numbers(found["Late Night Confidant: Nia Example"]) == [100, 1220, 1220]


def test_working_hours(found):
    assert numbers(found["Professional Relationship: Ana Example"]) == [100, 2201]


def test_your_own_volume_includes_groups(found):
    """The one insight that is not about a person counts like the headline: direct and group."""
    text = found["Your Texting Has Exploded"]
    sent_2026 = 500 + 600 + 5 + 4 + 1200 + 1
    assert numbers(text)[0] == sent_2026
    assert numbers(text)[1] in (825, 850)                 # 850; 825 if 12 June 2024 is cut off, see the comeback test


def test_group_noise_is_not_a_relationship(found):
    assert not [t for t, text in found.items() if "Cy Example" in t + text]
