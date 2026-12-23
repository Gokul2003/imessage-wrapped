"""The iPhone app in ios/ plays the story of story/data.py. These tests notice when one changes without the other.

What the app does with a story is tested in ios/WrappedTests: swift test --package-path ios
"""
import json
import re
from pathlib import Path

import pytest

from conftest import ROOT, run_main

IOS = ROOT / "ios"
EXAMPLE = IOS / "Wrapped/Resources/Example.json"

# In the story, but not on any card of the app. The web story does not show most of them either.
NOT_IN_THE_APP = {
    "people_count", "active_days", "novels", "my_photo", "groups.your_share", "groups.top.your_share", "top_people.sent", "top_people.received",
    "number_one.periods_at_top", "number_one.periods_total", "number_one.period_word", "number_one.first_date",
    "periods.busiest_label", "periods.distinct_leaders", "newcomer.ever_before", "busiest_day.weekday", "busiest_day.per_waking_minute",
    "clock.late_night_count", "clock.peak_weekday", "periods.items.total", "reply.fastest.n", "groups.top.received",
}
NAMES_ARE_KEYS = {"photos", "initials"}


def keys(value, path=""):
    """Every key of a story, such as "clock.peak_hour"."""
    if isinstance(value, list):
        return set().union(*(keys(v, path) for v in value)) if value else set()
    if not isinstance(value, dict) or path in NAMES_ARE_KEYS:
        return set()
    return {p for k, v in value.items() for p in {(path + "." + k).lstrip(".")} | keys(v, (path + "." + k).lstrip("."))}


def model():
    """The properties of every struct in Story.swift, each with the kind of thing it holds: {"Clock": {"hours": "Int"}}."""
    text = re.sub(r"//.*", "", (IOS / "Wrapped/Model/Story.swift").read_text(encoding="utf-8"))
    structs, inside = {}, []
    for part in re.finditer(r"\bstruct (\w+)[^{]*\{|\{|\}|\bvar ([^{}\n]+)", text):
        if part[1]:
            inside.append(structs.setdefault(part[1], {}))
        elif part[0] == "{":
            inside.append({})
        elif part[0] == "}":
            inside.pop()
        else:
            for one in part[2].split(","):
                name, kind = re.match(r"\s*(\w+)\s*(?::([^=]*))?", one).groups()
                inside[-1][name] = (re.findall(r"\w+", kind or "") or [""])[-1]
    return structs


def is_read(key, structs):
    """Whether Story.swift has a place for a key such as "clock.peak_hour"."""
    kind = "Story"
    for word in key.replace("avg_per_day", "average_per_day").split("."):
        first, *rest = word.split("_")
        kind = structs.get(kind, {}).get(first + "".join(w.capitalize() for w in rest))
        if kind is None:
            return False
    return True


@pytest.fixture(scope="module")
def example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


@pytest.mark.background
def test_the_example_is_a_story_of_today(tmp_path):
    """Made again with the code of today, it has the same parts. If not: python ios/Tools/make_example.py"""
    run_main(tmp_path, str(tmp_path / "new.json"), "--no-faces", script="ios/Tools/make_example.py").ok()
    new = json.loads((tmp_path / "new.json").read_text(encoding="utf-8"))
    assert keys(new) == keys(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_the_app_knows_every_part_of_the_story(example):
    """A new key belongs in ios/Wrapped/Model/Story.swift, or in NOT_IN_THE_APP when no card shows it."""
    structs = model()
    assert {k for k in keys(example) if not is_read(k, structs)} == NOT_IN_THE_APP


def test_every_card_of_the_page_is_in_the_app():
    from story import CARD_ORDER
    deck = (IOS / "Wrapped/Player/Deck.swift").read_text(encoding="utf-8")
    order = re.search(r"enum CardID[^{]*\{\s*case ([^\n]*)", deck)[1].split(", ")
    assert order == list(CARD_ORDER)


def test_the_example_shows_everything(example):
    """No card may be missing from it, and the pictures are small."""
    assert [k for k, v in example.items() if v in (None, [], {})] == ["my_photo"]
    assert Path(EXAMPLE).stat().st_size < 400_000
