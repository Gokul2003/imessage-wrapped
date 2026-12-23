"""The iPhone app in ios/ plays the story of story/data.py. These tests notice when one changes without the other.

What the app does with a story is tested in ios/WrappedTests: swift test --package-path ios
"""
import importlib.util
import json
import re
import zlib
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


# ---------------------------------------------------------------- the iPhone alone

def tool(name):
    spec = importlib.util.spec_from_file_location(name, IOS / f"Tools/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def swift(path):
    return (IOS / "Wrapped" / path).read_text(encoding="utf-8")


@pytest.mark.background
def test_the_phone_counts_like_the_mac(tmp_path):
    """ios/WrappedTests compares the phone with what the program said about invented histories. This is about whether it still says so. If
    not: change ios/Wrapped/Counting too, then python ios/Tools/make_histories.py"""
    run_main(tmp_path, "--check", script="ios/Tools/make_histories.py").ok()


def test_the_phone_has_the_same_word_lists():
    """If not: python ios/Tools/make_words.py. The dictionary itself is the one of the Mac that made the file."""
    make_words = tool("make_words")
    lines = zlib.decompress(make_words.FILE.read_bytes(), -15).decode().strip().split("\n")
    there = {name: set(words) for name, *words in (line.split(" ") for line in lines)}
    for name, words in make_words.lists().items():
        assert there[name] if name in ("dictionary", "proper") else there[name] == set(words), name


@pytest.fixture(scope="module")
def shortcut():
    make_shortcut = tool("make_shortcut")
    app = dict(BundleIdentifier="com.example.app", Name="App", TeamIdentifier="ABCDE12345")
    return [(a["WFWorkflowActionIdentifier"], a["WFWorkflowActionParameters"]) for a in make_shortcut.build(app)["WFWorkflowActions"]]


def test_the_shortcut_and_the_app_agree(shortcut):
    make_shortcut = tool("make_shortcut")
    settings, handover = swift("Reading/Shortcut.swift"), swift("Reading/Handover.swift")
    assert f'static let name = "{make_shortcut.NAME}"' in settings and f'static let version = "{make_shortcut.VERSION}"' in settings
    for sign in (make_shortcut.BETWEEN_MESSAGES, make_shortcut.BETWEEN_FIELDS):
        assert f'"\\u{{{ord(sign):04X}}}"' in handover
    assert f"static let most = {make_shortcut.MOST}\n" in swift("Reading/ReadingPlan.swift")
    # The words it compares with are the answers of the app
    words = {p["WFConditionalActionString"] for _, p in shortcut if "WFConditionalActionString" in p}
    assert words < set(re.search(r"enum Next: String \{ case ([^}]*)\}", swift("Reading/Reading.swift"))[1].strip().split(", "))


def test_the_shortcut_uses_the_steps_of_the_app(shortcut):
    """Their names and parameters are on the phones of others for good, so they must never change."""
    steps = {name: dict(re.findall(r"@Parameter\([^)]*\) var (\w+): ([\w?]+)", body))
             for name, body in re.findall(r"struct (\w+): AppIntent \{(.*?)\n\}", swift("Reading/Steps.swift"), flags=re.S)}
    used = [(p["AppIntentDescriptor"]["AppIntentIdentifier"], set(p) - {"UUID", "AppIntentDescriptor"}) for name, p in shortcut if name.startswith("com.example.app.")]
    assert {name for name, _ in used} == set(steps) == {"StartReading", "NextPart", "PartStart", "PartEnd", "KeepPart"}
    for name, given in used:
        assert {k for k, kind in steps[name].items() if not kind.endswith("?")} <= given <= set(steps[name]), name
    assert steps["KeepPart"] == dict(run="String", count="Int", dates="String?", people="String?", chats="String?", texts="String?", kinds="String?", rows="String?")


def test_the_shortcut_is_put_together_properly(shortcut):
    """Blocks close in the right order, and nothing is used before it is there."""
    known, blocks = {"Repeat Item 3"}, []
    for name, p in shortcut:
        for reference in re.finditer(r"'(VariableName|OutputUUID)': '([^']+)'", str(p)):
            assert reference[2] in known, f"{name} uses {reference[2]} too early"
        mode = p.get("WFControlFlowMode")
        if mode == 0:
            blocks.append((name, p["GroupingIdentifier"]))
        elif mode is not None:
            assert blocks[-1] == (name, p["GroupingIdentifier"])
        if mode == 2:
            blocks.pop()
        known |= {p["UUID"], p.get("WFVariableName")}
    assert not blocks
    # iOS would ask whether the app may have the result of the last action
    assert shortcut[-1][0] == "is.workflow.actions.nothing"


def test_the_shortcut_is_made_for_the_team_of_the_app(tmp_path, monkeypatch):
    make_shortcut = tool("make_shortcut")
    monkeypatch.setattr(make_shortcut, "IOS", tmp_path)
    monkeypatch.setattr(make_shortcut.subprocess, "run", lambda *_, **__: pytest.fail("it went to Apple"))
    monkeypatch.setattr("sys.argv", ["make_shortcut.py", "--sign"])
    with pytest.raises(SystemExit):
        make_shortcut.main()
    for folder, name, line in (("Wrapped.xcodeproj", "project.pbxproj", "\t\t\tDEVELOPMENT_TEAM = ABCDE12345;\n"), ("Config", "Local.xcconfig", "DEVELOPMENT_TEAM = ZYXWV98765\n")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text(line)
        assert make_shortcut.chosen_team() in line
