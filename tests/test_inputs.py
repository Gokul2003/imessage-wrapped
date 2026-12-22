"""What the analysis hands to the charts, checked on small made-up tables instead of through a page.

The main history (test_counts) has the totals. This is about whose number is whose, which end of a
ranking is shown, and whether groups are in or out.
"""
from datetime import datetime, timedelta

import pandas as pd
import pytest

from analysis import report_inputs, summary
from checks import ZONE, table

ANA, BEN, CY, DEE = "Ana Castellan", "Ben Okoro", "Cy Lindqvist", "Dee Varga"


NOTHING_LEFT_OUT = pd.DataFrame({"message_id": [], "year": [], "reason": pd.Series([], dtype=object), "is_group": pd.Series([], dtype=bool)})


@pytest.fixture
def build(monkeypatch, capsys):
    """build(df) -> (kwargs of the report, {chart function: (data, options)})."""
    charts = {}
    for name in [n for n in dir(report_inputs) if n.startswith("create_")]:
        def spy(data, _name=name, **options):
            charts.setdefault(_name, []).append((data, options))
        monkeypatch.setattr(report_inputs, name, spy)
    monkeypatch.setattr(report_inputs, "create_yearly_volume_bar", lambda *a, **k: type("Bars", (), {"update_layout": lambda *a, **k: 0})())
    return lambda df, year=None: (report_inputs.build_report_inputs(df, NOTHING_LEFT_OUT, year), charts)


def talk(person, pairs, start, you_after=60, they_after=60, mine="fine by me", theirs="fine by me", both=2, group=None, every=timedelta(hours=8)):
    """`pairs` times: they write, you answer after you_after seconds, and they answer that."""
    rows = []
    for i in range(pairs):
        t = start + i * every
        rows += [(group, person, 0, t, theirs), (group, None if group else person, 1, t + timedelta(seconds=you_after), mine)]
        if both == 2:
            rows.append((group, person, 0, t + timedelta(seconds=you_after + they_after), theirs))
    return rows


START = datetime(2026, 1, 5, 9, tzinfo=ZONE)


def test_fastest_replies_are_yours_and_the_quickest_first(build):
    rows = []
    for person, you, they in ((ANA, 240, 5), (BEN, 30, 900), (CY, 90, 600), (DEE, 600, 1)):
        rows += talk(person, 40, START, you, they)
    rows += talk("Eli Marchetti", 10, START, 1, 1)                          # too few replies to say anything
    kwargs, _ = build(table(rows))
    assert [(r["contact_name"], r["response_time_min"], r["responses"]) for r in kwargs["charts"]["fastest_responses_2025"]] \
        == [(BEN, 0.5, 40), (CY, 1.5, 40), (ANA, 4.0, 40)]


def test_balance_is_sent_against_received_in_direct_chats(build):
    rows = talk(ANA, 20, START, both=2) + [(None, BEN, 1, START + timedelta(days=i), "hello again") for i in range(30)] \
        + talk(BEN, 10, START, both=1)
    rows += [("Lake House", ANA, 0, START + timedelta(hours=i), "in the group") for i in range(50)]
    _, charts = build(table(rows))
    (data, _), = charts["create_lopsidedness_scatter"]
    shown = data.set_index("contact_name")
    assert shown[["sent", "received"]].astype(int).to_dict("index") == {ANA: {"sent": 20, "received": 40}, BEN: {"sent": 40, "received": 10}}
    assert shown["lopsidedness"][ANA] == pytest.approx(20 / 40.1) and shown["lopsidedness"][BEN] == pytest.approx(40 / 10.1)


def test_mood_is_about_direct_chats_best_first(build):
    """Ben is cheerful in private and sad in the group; only the first is about the two of you."""
    rows = talk(BEN, 110, START, mine="love it", theirs="excellent") + talk(ANA, 110, START, mine="so sad", theirs="terrible")
    rows += [("Lake House", BEN, 0, START + timedelta(hours=i), "terrible") for i in range(900)]
    kwargs, charts = build(table(rows))
    (best, _), (worst, how) = charts["create_sentiment_bar"]
    assert list(best["contact_name"]) == list(worst["contact_name"]) == [BEN, ANA] and how["worst"]
    assert best["avg_sentiment"].iloc[0] > .3 and best["avg_sentiment"].iloc[1] < -.3
    assert list(best["total_messages"]) == [330, 330]


def test_questions_count_everything_you_send(build):
    rows = talk(ANA, 30, START, mine="fine by me") + talk(BEN, 10, START, mine="where are you?", theirs="why?", group="Lake House")
    _, charts = build(table(rows))
    (data, _), = charts["create_question_ratio_line"]
    assert data[["year", "total", "questions"]].astype(int).values.tolist() == [[2026, 40, 10]]
    assert data["question_pct"].tolist() == [25.0]


def test_topics_include_what_you_say_in_groups(build):
    rows = talk(ANA, 80, START, mine="sourdough bread oven") + talk(BEN, 80, START, mine="glacier hiking boots", group="Lake House")
    kwargs, _ = build(table(rows))
    words = " ".join(kwargs["topics_df"]["top_words"])
    assert "sourdough" in words and "glacier" in words


def test_a_history_without_groups_still_has_the_columns(build):
    kwargs, _ = build(table(talk(ANA, 10, START)))
    assert len(kwargs["top_groups"]) == 0
    assert list(kwargs["top_groups"].columns) == summary.TOP_GROUP_FIELDS
    with_groups, _ = build(table(talk(ANA, 10, START, group="Lake House")))
    assert list(with_groups["top_groups"].columns) == summary.TOP_GROUP_FIELDS


@pytest.mark.parametrize("block,key,problem", [
    (None, "total_messages", "direct + group"), (None, "total_sent", "sent + received"), ("direct", "total", "sum over people"),
    ("direct", "sent", "direct sent + received"), ("group", "received", "group sent + received"), ("group", "total", "sum over groups")])
def test_numbers_that_do_not_add_up_are_noticed(build, block, key, problem):
    df = table(talk(ANA, 12, START) + talk(BEN, 7, START, group="Lake House"))
    stats = build(df)[0]["stats"]
    assert summary.find_mismatches(stats, df) == []
    (stats[block] if block else stats)[key] += 1
    assert any(p.startswith(problem + " is") for p in summary.find_mismatches(stats, df))


def test_a_message_counted_twice_is_noticed(build):
    df = table(talk(ANA, 12, START))
    stats = build(df)[0]["stats"]
    df.loc[3, "message_id"] = df.loc[4, "message_id"]
    assert summary.find_mismatches(stats, df) == ["messages counted twice is 1, expected 0"]


@pytest.mark.parametrize("text,found", [
    ("© 2026 ® ™ ▪ ▫", []), ("©️", ["©️"]), ("™️ and ▪️", ["™️", "▪️"]), ("❤", ["❤️"]), ("☀️☀", ["☀️", "☀️"]), ("🕷", ["🕷️"])])
def test_symbols_that_are_shown_as_text_are_not_emoji(text, found):
    from analysis.content import extract_emojis
    assert extract_emojis(text) == found
