"""The numbers of the click-through story (story/data.py).

Three kinds of history, all invented:
- the demo Mac, through the real program, against the answers fakemac.py worked out on its own;
- `trap`, where counting a person's group messages, or leaving groups out of a total, would change
  every answer; the right ones are written down next to it;
- tiny and lopsided ones, written by hand as message rows.
"""
import json
import plistlib
import re
import sqlite3
import statistics
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import config
from analysis.summary import build_stats
from checks import base, check_groups, people_of
from conftest import named_run, run_main
from fakemac import ME, FakeMac
from report import generate_report
from story import add_photos, generate_story, render_story
from story.data import build_story_data, without_photos
from story.words import AVATAR_CSS, avatar
from test_photos import BLUE, GREEN, RED, is_color, look, png

TZ = ZoneInfo("America/Chicago")
ANA, BEN, CY, DEE, TESS = "Ana Castellan", "Ben Okoro", "Cy Lindqvist", "Dee Marsh", "Tess Moreau"
PURPLE, ORANGE = (120, 0, 160), (255, 140, 0)


# ---------------------------------------------------------------- histories written by hand

class History:
    """Message rows with the columns that contacts.name_conversations leaves behind."""

    def __init__(self):
        self.rows, self._handles = [], {}

    def handle(self, name):
        return self._handles.setdefault(name, "+1202555%04d" % (100 + len(self._handles)))

    def _add(self, me, at, text, **columns):
        self.rows.append(dict(message_id=len(self.rows) + 1, is_from_me=int(me), text=text, text_clean=text.strip("\ufffc"),
                              datetime=at.replace(tzinfo=TZ), **columns))

    def direct(self, person, me, at, text="see you at the pier"):
        self._add(me, at, text, is_group=False, chat_key="direct:" + self.handle(person), contact_id=self.handle(person),
                  contact_name=person, group_name=None, group_named=False, group_members=0)

    def group(self, name, sender, at, text="see you at the pier", key=None, members=4, named=True):
        """sender: a person, ME, or '?' for somebody who is not in Contacts."""
        known = sender not in (ME, "?")
        self._add(sender is ME, at, text, is_group=True, chat_key="group:" + (key or name),
                  contact_id=None if sender is ME else self.handle(sender), contact_name=sender if known else None,
                  group_name=name, group_named=named, group_members=members)

    def frame(self):
        df = pd.DataFrame(self.rows)
        df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert("America/Chicago")
        when = df["datetime"].dt
        return df.assign(year=when.year, month=when.month, hour=when.hour, day_of_week=when.dayofweek, date=when.date)

    def story(self, year=None, **options):
        """S, from the same inputs that main.py hands over."""
        every = self.frame()
        rows = every if year is None else every[every["year"] == year]
        stats = build_stats(rows, "all" if year is None else "year", year)
        kwargs = {"stats": stats, "year_mode": year is not None, "focus_year": year}
        return checked(build_story_data(kwargs, df=rows, df_all=every, **{"photos": False, **options}))


def checked(S):
    """What must hold in every story, however small."""
    json.dumps(S, allow_nan=False)
    direct, groups = S["direct"] or {"total": 0, "sent": 0, "received": 0}, S["groups"]
    in_groups = groups or {"total": 0, "sent": 0, "received": 0}
    for key in ("total", "sent", "received"):
        assert (S[key] or 0) == direct[key] + in_groups[key], key
    if S["clock"]:
        assert sum(S["clock"]["hours"]) == S["total"]
        assert S["clock"]["late_night_count"] == sum(S["clock"]["hours"][:4])
    people = S["top_people"] or []
    for p in people:
        assert p["sent"] + p["received"] == p["total"]
        assert p["share"] == round(p["total"] / direct["total"], 3)
    assert [p["total"] for p in people] == sorted((p["total"] for p in people), reverse=True)
    if S["periods"]:
        assert sum(x["total"] for x in S["periods"]["items"]) == direct["total"]
        assert all(x["count"] <= x["total"] for x in S["periods"]["items"])
    if groups:
        assert sum(g["total"] for g in groups["top"]) <= groups["total"]
        assert groups["count"] > 5 or sum(g["total"] for g in groups["top"]) == groups["total"]
        for g in groups["top"]:
            assert g["sent"] + g["received"] == g["total"] and g["your_share"] == round(g["sent"] / g["total"], 3)
    day = S["busiest_day"]
    if day:
        assert day["direct_count"] + day["group_count"] == day["count"]
        assert day["top_count"] <= day["group_count" if day["top_kind"] == "group" else "direct_count"]
    if S["guess"]:
        assert S["guess"]["answer"] in S["guess"]["options"] and len(set(S["guess"]["options"])) == len(S["guess"]["options"])
        assert S["guess"]["answer"] == S["number_one"]["name"] == people[0]["name"]
    assert set(S["photos"]) <= set(S["initials"]) and all(S["initials"].values())
    if S["persona"]:
        assert 1 <= len(S["persona"]["evidence"]) <= 3
    return S


# ---------------------------------------------------------------- the demo Mac

DEMO = [pytest.param(n, marks=pytest.mark.runs(n, "demo_all")) for n in ("demo_all", "demo_2026", "demo_2025")]
_stories = {}


@pytest.fixture(params=DEMO)
def run(request, ran):
    return ran[request.param].ok()


@pytest.fixture
def S(run, ran):
    if run.year not in _stories:
        _stories[run.year] = checked(build_story_data(run.inputs, df_all=ran["demo_all"].messages, photos=False))
    return _stories[run.year]


@pytest.fixture
def want(run):
    return run.expected


@pytest.fixture
def rows(run, demo):
    return sorted(demo.counted(run.year), key=lambda r: r.utc)


def test_totals_cover_every_message(S, want):
    for key in ("total", "sent", "received", "first_date", "last_date", "days_in_range", "active_days", "words_sent"):
        assert S[key] == want[key], key
    assert S["avg_per_day"] == pytest.approx(want["total"] / want["days_in_range"], abs=0.051)
    assert S["people_count"] == want["direct"]["people"]


def test_one_on_one_and_group_blocks(S, want):
    assert S["direct"] == {k: want["direct"][k] for k in ("total", "sent", "received", "people")}
    assert {k: S["groups"][k] for k in ("total", "sent", "received")} == {k: want["group"][k] for k in ("total", "sent", "received")}
    assert S["groups"]["count"] == want["group"]["chats"]
    assert S["groups"]["your_share"] == round(want["group"]["your_share"], 3)


def test_top_groups(S, want):
    top = S["groups"]["top"]
    assert len(top) == 5
    assert [g["total"] for g in top] == [g["total"] for g in want["groups"][:5]]
    check_groups([(g["name"], g["total"], g["sent"], g["received"]) for g in top], want["groups"])
    for shown, right in zip(top, want["groups"]):
        assert (shown["named"], shown["members"]) == (right["named"], right["members"])
    talker = {k: S["groups"]["top_talker"][k] for k in ("name", "count", "chats")}
    assert talker in want["top_talker"]


def test_people_are_ranked_by_one_on_one_messages(S, want):
    ranked = sorted(want["people"], key=lambda p: -p["total"])
    assert [p["total"] for p in S["top_people"]] == [p["total"] for p in ranked[:5]]
    assert not Counter((base(p["name"]), p["total"], p["sent"], p["received"]) for p in S["top_people"]) - people_of(want)
    one = S["number_one"]
    assert (one["name"], one["total"], one["first_date"]) == (ranked[0]["label"], ranked[0]["total"], ranked[0]["first"])
    assert one["share"] == round(ranked[0]["total"] / want["direct"]["total"], 3)
    assert TESS not in json.dumps([S["top_people"], S["guess"], S["periods"], S["streak"]])      # only ever in groups


def test_leader_of_every_month_or_year(S, rows, run):
    counts = {}
    for r in rows:
        if r.convo.kind == "direct":
            when = r.local.strftime("%b") if run.year else str(r.local.year)
            counts.setdefault(when, Counter())[r.convo.person.label] += 1
    assert [x["label"] for x in S["periods"]["items"]] == list(counts)
    for x in S["periods"]["items"]:
        assert (x["count"], x["total"]) == (max(counts[x["label"]].values()), sum(counts[x["label"]].values()))
        assert counts[x["label"]][x["name"]] == x["count"]
    assert S["number_one"]["periods_at_top"] == sum(x["name"] == S["number_one"]["name"] for x in S["periods"]["items"])
    busiest = max(sum(c.values()) for c in counts.values())
    assert sum(counts[S["periods"]["busiest_label"]].values()) == busiest


def test_streak(S, want):
    s = S["streak"]
    assert {"contact": s["name"], "days": s["days"], "start": s["start"], "end": s["end"]} in want["longest_streak"]
    assert s["ongoing"] is ((date.fromisoformat(want["last_date"]) - date.fromisoformat(s["end"])).days <= 1)


def test_busiest_day(S, want):
    b = S["busiest_day"]
    got = {"date": b["date"], "count": b["count"], "direct_count": b["direct_count"], "group_count": b["group_count"],
           "top_kind": b["top_kind"], "top_contact": b["top_name"], "top_contact_count": b["top_count"]}
    assert got in want["busiest_day"]
    assert b["times_average"] == pytest.approx(b["count"] * want["days_in_range"] / want["total"], abs=0.051)
    assert b["weekday"] == date.fromisoformat(b["date"]).strftime("%A")


def test_clock(S, want):
    c = S["clock"]
    assert c["hours"] == want["hours"]
    assert c["peak_hour"] in want["most_active_hour"] and c["peak_weekday"] in want["most_active_weekday"]
    assert c["late_night_share"] == pytest.approx(want["late_night_pct"], abs=0.0006)


def test_reply_times_come_from_one_on_one_chats(S, want, rows):
    assert (S["reply"]["you_n"], S["reply"]["them_n"]) == (want["reply_counts"]["you"], want["reply_counts"]["them"])
    assert S["reply"]["you_sec"] == pytest.approx(want["median_reply_min_you"] * 60, abs=1)
    assert S["reply"]["them_sec"] == pytest.approx(want["median_reply_min_them"] * 60, abs=1)
    chats, mine = {}, {}
    for r in rows:
        if r.convo.kind == "direct":
            chats.setdefault(r.convo.person.label, []).append(r)
    for name, rs in chats.items():
        gaps = [b.utc - a.utc for a, b in zip(rs, rs[1:]) if b.from_me and not a.from_me and 0 < b.utc - a.utc < 86400]
        if len(gaps) >= max(30, 0.005 * want["reply_counts"]["you"]):
            mine[name] = statistics.median(gaps), len(gaps)
    fastest = S["reply"]["fastest"]
    assert fastest["sec"] == pytest.approx(min(m for m, _ in mine.values()), abs=1)
    assert mine[fastest["name"]][1] == fastest["n"]


def test_emoji_are_ranked_by_texts_that_contain_them(S, rows, want):
    texts = Counter(e for r in rows if r.from_me for e in set(r.emojis))
    assert [(x["e"], x["n"]) for x in S["emoji"]["top"]] == [(x["e"], texts[x["e"]]) for x in S["emoji"]["top"]]
    assert [x["n"] for x in S["emoji"]["top"]] == [n for _, n in texts.most_common(5)]
    assert S["emoji"]["total"] == sum(want["emojis_sent"].values())
    assert S["emoji"]["distinct"] == len(want["emojis_sent"])


# ---------------------------------------------------------------- where mixing the scopes gives another answer

def _trap():
    """Ends on June 30, 2026. One-on-one in 2026: Ana 400, Dee 340, Ben 100, Cy 10. But Ben and Cy
    write most of what is said in the groups, and Dee was in one of them a year before she wrote to you."""
    h, day = History(), timedelta(days=1)
    h.direct(ANA, True, datetime(2025, 1, 2, 12))
    h.direct(ANA, False, datetime(2025, 1, 2, 12, 5))
    for i in range(200):
        h.group("Lake House", DEE, datetime(2025, 3, 1, 9) + i * day)
    # Ana: 100 days in a row; you answer after 50 seconds, she after 30. Each day a bit later than
    # the one before, so the first text of a day is no reply (a full day has passed)
    for i in range(100):
        t = datetime(2026, 1, 5, 10) + i * day + timedelta(minutes=3 * i)
        for k, (me, after) in enumerate(((False, 0), (True, 50), (False, 80), (True, 130))):
            h.direct(ANA, me, t + timedelta(seconds=after), "laughing 😂" if me and i < 7 and k == 1 else "see you at the pier")
    for i in range(5):
        for k in range(20):
            h.direct(BEN, k % 2 == 1, datetime(2026, 4, 20, 18, k) + i * day)
    for i in range(5):
        h.direct(CY, False, datetime(2026, 6, 1, 8) + i * day)
        h.direct(CY, True, datetime(2026, 6, 1, 8, 30) + i * day)
    for i in range(32):
        for k in range(10):
            h.direct(DEE, k % 2 == 1, datetime(2026, 5, 20, 20, 3 * k) + i * day)
    for k in range(20):
        h.direct(DEE, k % 2 == 1, datetime(2026, 6, 25, 20, k))
    # Groups: you and Cy every day for 110 days, answering within 5 seconds, he at 2 AM and all
    for i in range(110):
        h.group("Lake House", CY, datetime(2026, 3, 10, 2) + i * day)
        h.group("Lake House", ME, datetime(2026, 3, 10, 2, 0, 5) + i * day if i < 10 else datetime(2026, 3, 10, 13) + i * day,
                "🎉🎉🎉🎉🎉" if i < 4 else "see you at the pier")
    for k in range(600):
        h.group("Lake House", BEN, datetime(2026, 6, 25, 9) + timedelta(seconds=60 * k))
    for k in range(30):
        h.group("Family", ME if k < 6 else "?", datetime(2026, 2, 3, 12, k), key="family-1", members=3)
    for k in range(20):
        h.group("Family", BEN, datetime(2026, 2, 4, 12, k), key="family-2", members=7)
    h.group(ANA, TESS, datetime(2026, 2, 5, 12))                      # a group that is called like a person
    h.group("Pier", ME, datetime(2026, 6, 30, 12), named=False)
    return h


@pytest.fixture(scope="module")
def trap():
    return _trap().story(2026)


def test_trap_totals(trap):
    assert trap["direct"] == {"total": 850, "sent": 200 + 50 + 5 + 170, "received": 425, "people": 4}
    assert {k: trap["groups"][k] for k in ("total", "sent", "received", "count", "your_share")} \
        == {"total": 872, "sent": 117, "received": 755, "count": 5, "your_share": 0.134}
    assert (trap["total"], trap["sent"], trap["received"], trap["people_count"]) == (1722, 542, 1180, 4)


def test_trap_people(trap):
    """With their group messages Ben would lead with 720, and Dee would not be new."""
    assert [(p["name"], p["total"], p["share"]) for p in trap["top_people"]] \
        == [(ANA, 400, 0.471), (DEE, 340, 0.4), (BEN, 100, 0.118), (CY, 10, 0.012)]
    assert (trap["number_one"]["name"], trap["number_one"]["per_day"]) == (ANA, round(400 / 177, 1))
    assert [(x["label"], x["name"], x["count"], x["total"]) for x in trap["periods"]["items"]] == [
        ("Jan", ANA, 108, 108), ("Feb", ANA, 112, 112), ("Mar", ANA, 124, 124), ("Apr", BEN, 100, 156),
        ("May", DEE, 120, 120), ("Jun", DEE, 220, 230)]
    new = trap["newcomer"]
    assert (new["name"], new["before"], new["now"], new["ever_before"], new["first_date"]) == (DEE, 0, 340, 0, "2026-05-20")
    assert new["per_day"] == round(340 / 42, 1)
    assert new["before_in_groups"] > 0      # so the card must not say that Dee was silent last year


def test_trap_streak_and_replies(trap):
    """The 110 days in the group are not a streak with Cy, and quick answers there are not replies to him."""
    s = trap["streak"]
    assert (s["name"], s["days"], s["start"], s["end"], s["ongoing"]) == (ANA, 100, "2026-01-05", "2026-04-14", False)
    r = trap["reply"]
    assert (r["you_sec"], r["them_sec"]) == (60, 180)
    # You: twice a day to Ana, 10 answers a day to Ben, 1 to Cy, 5 to Dee, and 10 on the last evening.
    # They: Ana once a day, and once more when daylight saving makes a day short; the others also the next day
    assert (r["you_n"], r["them_n"]) == (200 + 50 + 5 + 170, 100 + 1 + 5 * 9 + 4 + 4 + 32 * 4 + 31 + 9)
    assert r["fastest"] == {"name": ANA, "sec": 50, "n": 200}


def test_trap_busiest_day_is_a_group_day(trap):
    b = trap["busiest_day"]
    assert (b["date"], b["count"], b["direct_count"], b["group_count"]) == ("2026-06-25", 622, 20, 602)
    assert (b["top_kind"], b["top_name"], b["top_count"]) == ("group", "Lake House", 602)
    assert b["times_average"] == round(622 * 177 / 1722, 1)


def test_trap_habits_cover_all_messages(trap):
    assert trap["clock"]["late_night_count"] == 120 and trap["clock"]["late_night_share"] == round(120 / 1722, 3)
    # By texts: 7 with a laugh, 4 with a party. By single emoji the party would win with 20
    assert trap["emoji"] == {"top": [{"e": "😂", "n": 7}, {"e": "🎉", "n": 4}], "unit": "texts", "total": 27, "distinct": 2,
                             "scope": "sent"}
    assert trap["words_sent"] == 5 * (542 - 7 - 4) + 7


def test_groups_with_one_name_stay_apart(trap):
    top = [(g["name"], g["total"], g["sent"], g["members"], g["named"]) for g in trap["groups"]["top"]]
    assert top == [("Lake House", 820, 110, 4, True), ("Family", 30, 6, 3, True), ("Family", 20, 0, 7, True),
                   (ANA, 1, 0, 4, True), ("Pier", 1, 1, 4, False)]
    assert trap["groups"]["top_talker"] == {"name": BEN, "count": 620, "chats": 2, "photo": None}


def test_trap_for_all_time():
    S = _trap().story()
    assert (S["total"], S["direct"]["total"], S["groups"]["total"]) == (1924, 852, 1072)
    assert [(x["label"], x["name"], x["count"]) for x in S["periods"]["items"]] == [("2025", ANA, 2), ("2026", ANA, 400)]
    assert (S["period_label"], S["newcomer"]["name"], S["newcomer"]["before_label"]) == ("2025–2026", DEE, "2025")


def test_without_stats_the_rows_are_counted(trap):
    every = _trap().frame()
    S = build_story_data({"year_mode": True, "focus_year": 2026}, df_all=every, photos=False)
    assert S == trap
    old = {"stats": {"mode": "year", "focus_year": 2026, "total_messages": 850, "total_sent": 425}}     # no split: not usable
    assert build_story_data(old, df_all=every, photos=False) == trap


def test_rows_from_before_groups_were_counted():
    """An older messages.parquet has no is_group column: everything in it is one-on-one."""
    every = _trap().frame()
    old = every[~every["is_group"] & (every["year"] == 2026)][["contact_name", "datetime", "is_from_me", "text"]]
    S = checked(build_story_data({}, df=old, photos=False))
    assert (S["total"], S["groups"], S["top_people"][0]["name"]) == (850, None, ANA)


# ---------------------------------------------------------------- phrases

def test_phrases_count_texts_sent_in_groups_too():
    """'no clue' and 'blah blah blah' are only ever said in groups, 'one sec' only to single people."""
    h = History()
    sayings = [("no clue", 24), ("one sec", 18), ("blah blah blah", 12)]
    for i in range(240):
        k, turn = i % 10, i // 10
        when = datetime(2026, 1 + turn % 6, 1 + turn, 12, k)
        text = sayings[k][0] if k < 3 and turn < sayings[k][1] else "i will be there later"
        if k == 1:
            h.direct((ANA, BEN, CY, DEE, TESS)[turn % 5], True, when, text)
        else:
            h.group("Group %d" % (turn % 7), ME, when, text)
        h.direct(ANA, False, when + timedelta(minutes=20), "that soup was excellent")
    assert h.story(2026)["phrases"] == [{"text": t, "n": n} for t, n in sayings]


# ---------------------------------------------------------------- persona

def _chatter(h, person, days, per_day=4, me_every=2, hour=15, text="see you at the pier", gap=600, start=datetime(2026, 1, 1)):
    for i in range(days):
        for k in range(per_day):
            h.direct(person, k % me_every == me_every - 1, start.replace(hour=hour) + timedelta(days=i, seconds=gap * k), text)


def test_one_dominant_chat_is_not_a_social_butterfly():
    """Ten people a day, but 4 in 10 messages go back and forth with one of them."""
    crowd = ["Friend %s" % c for c in "ABCDEFGHI"]
    h = History()
    for p in crowd:
        _chatter(h, p, 30, per_day=2)
    even = h.story(2026)["persona"]
    assert (even["id"], even["line"]) == (
        "butterfly", "On an average day you go back and forth one-on-one with about 9 different people.")
    assert even["evidence"] == ["9.0, to be exact", "Your record: 9 in one day", "9 people one-on-one"]
    _chatter(h, ANA, 30, per_day=12)
    one = h.story(2026)["persona"]
    assert (one["id"], one["line"]) == ("onechat", "40% of your one-on-one messages are in a single chat.")
    assert one["evidence"] == ["Runner-up: 6.7%", "8 other people share the rest", "360 messages in your top chat"]


def test_somebody_elses_nights_do_not_make_you_a_night_owl():
    h = History()
    _chatter(h, ANA, 20, per_day=10)
    for i in range(400):
        h.group("Lake House", BEN, datetime(2026, 1, 1 + i % 20, 2, i % 60))
    S = h.story(2026)
    assert S["clock"]["late_night_share"] == round(400 / 600, 3) and S["persona"]["id"] != "nightowl"
    for i in range(80):
        h.group("Lake House", ME, datetime(2026, 1, 1 + i % 20, 3, i % 60))
    p = h.story(2026)["persona"]
    assert (p["id"], p["line"]) == ("nightowl", "44% of the texts you send go out between midnight and 4 AM.")
    assert p["evidence"] == ["80 messages sent from midnight to 4 AM", "180 messages sent (groups included)", "You texted on 20 of 20 days"]


def test_days_on_which_only_others_wrote_are_not_yours():
    h = History()
    for i in range(100):
        h.group("Lake House", BEN, datetime(2026, 1, 1, 12) + timedelta(days=i))
        h.direct((ANA, BEN, CY, DEE, TESS)[i % 5], True, datetime(2026, 1, 1, 13) + timedelta(days=i // 2, minutes=i))
        h.direct((ANA, BEN, CY, DEE, TESS)[i % 5], False, datetime(2026, 1, 1, 14) + timedelta(days=i // 2, minutes=i))
    S = h.story(2026)
    assert (S["active_days"], S["days_in_range"]) == (100, 100)
    assert S["persona"]["id"] != "regular" and "You texted on 100" not in json.dumps(S["persona"])


def test_groups_get_their_own_persona():
    h = History()
    for i in range(300):
        h.group(("Lake House", "Family")[i % 2], ME if i % 3 == 0 else BEN, datetime(2026, 1, 1, 12) + timedelta(hours=i))
    h.group("Book Club", BEN, datetime(2026, 1, 9, 12))
    p = h.story(2026)["persona"]
    assert (p["id"], p["line"]) == ("group", "100% of the texts you send go to group chats.")
    assert p["evidence"] == ["100 messages sent to groups", "You wrote in 2 of 3 groups", "33% of the messages there are yours"]


@pytest.mark.parametrize("text, wanted, first", [
    ("we are nearly at the harbor and that soup was excellent so who has the spare keys for the old boat", "novelist", "21.0 words per text you send"),
    ("on it", "brief", "2.0 words per text you send"),
    ("love it 🎉🎉 we did it now", "emoji", "200 emoji per 100 texts you send"),
])
def test_personas_about_your_texts(text, wanted, first):
    h = History()
    for p in (ANA, BEN, CY, DEE):
        _chatter(h, p, 13, per_day=6, text=text, start=datetime(2026, 1, 1))
    p = h.story(2026)["persona"]
    assert (p["id"], p["evidence"][0]) == (wanted, first)


def test_no_persona_from_a_handful_of_messages():
    h = History()
    _chatter(h, ANA, 10, per_day=4)
    assert h.story(2026)["persona"] is None


# ---------------------------------------------------------------- small, lopsided and empty

def _groups_only(h):
    for i in range(30):
        h.group("Lake House", (ME, ANA, "?")[i % 3], datetime(2026, 5, 1 + i // 2, 10, i))


def _direct_only(h):
    for i in range(30):
        h.direct((ANA, BEN)[i % 3 == 0], i % 2 == 0, datetime(2026, 5, 1 + i // 2, 10, i))


def _never_wrote(h):
    for i in range(12):
        h.group("Lake House", BEN, datetime(2026, 5, 1 + i, 10))


def _only_photos(h):
    for i in range(12):
        h.direct(ANA, i % 2 == 0, datetime(2026, 5, 1 + i, 10), "\ufffc")
        h.group("Lake House", ME, datetime(2026, 5, 1 + i, 11), "\ufffc")


def _one_message(h):
    h.direct(ANA, False, datetime(2026, 5, 1, 10))


def _one_group_message(h):
    h.group("Lake House", "?", datetime(2026, 5, 1, 10))


@pytest.mark.parametrize("year", [None, 2026])
@pytest.mark.parametrize("build", [_groups_only, _direct_only, _never_wrote, _only_photos, _one_message, _one_group_message])
def test_small_histories(build, year, capsys):
    h = History()
    build(h)
    S = h.story(year)
    assert S["total"] == len(h.rows)
    if build in (_groups_only, _never_wrote, _one_group_message):
        assert S["direct"] == {"total": 0, "sent": 0, "received": 0, "people": 0}
        for key in ("top_people", "guess", "number_one", "periods", "newcomer", "streak", "reply"):
            assert S[key] is None, key
        assert S["groups"]["total"] == S["total"] and S["busiest_day"]["top_kind"] == "group"
    else:
        assert S["number_one"]["name"] == ANA
        assert (S["groups"] is None) == (build is not _only_photos)
    assert S["emoji"] is None and S["phrases"] is None
    assert "skipped" not in capsys.readouterr().out
    page = re.sub(r"<(script|style)>.*?</\1>", "", render_story(S), flags=re.S)
    assert not re.search(r"\b(None|nan|NaN|NaT|inf)\b", page)
    assert not re.search(r"\((?!no data|not built)\w+\)", capsys.readouterr().err), "a card failed on a small history"


@pytest.mark.parametrize("kwargs", [{}, None, {"stats": {}}, {"stats": build_stats(pd.DataFrame(), "all")}])
def test_nothing_at_all(kwargs):
    S = build_story_data(kwargs, df=pd.DataFrame(), df_all=None)
    assert not S["total"] and S["number_one"] is None and S["groups"] is None
    assert (S["photos"], S["initials"], S["my_photo"]) == ({}, {}, None)


def test_stats_without_rows_still_give_the_headlines(trap):
    """The rows can be missing (messages.parquet deleted): what the report's inputs hold is enough for most cards."""
    every = _trap().frame()
    rows = every[every["year"] == 2026]
    S = build_story_data({"stats": build_stats(rows, "year", 2026), "year_mode": True}, photos=False)
    for key in ("total", "direct", "busiest_day", "streak"):
        assert S[key] == trap[key], key
    assert S["groups"] == trap["groups"]


# ---------------------------------------------------------------- photos

def _story_mac():
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101", "(202) 555-0101", ["ana@example.com"])
    ben, cy = m.saved("Ben", "Okoro", "+12025550102"), m.saved("Cy", "Lindqvist", "+12025550103")
    tess = m.saved("Tess", "Moreau", "+447700900116", "07700 900116")
    for p, n in ((ana, 40), (ben, 20), (cy, 10)):
        c = m.direct(p)
        for i in range(n):
            via = "ana@example.com" if p is ana and i % 4 == 0 else None
            m.send(c, (ME, p)[i % 2], m.local(2026, 5, 1 + i // 4, 10, i), "see you at the pier", via=via)
    lake = m.group("Lake House", [ana, ben, tess])
    m.group_chat(lake)                                      # the same people and name under another group_id
    twins = [m.group("Family", [ana, ben]), m.group("Family", [cy, tess])]
    like_ana = m.group("Ana Castellan", [ben, tess])        # no photo: it must not get Ana's
    for g, n in ((lake, 60), (twins[0], 12), (twins[1], 9), (like_ana, 6)):
        for i in range(n):
            m.send(g, (tess, ME, tess, g.members[0])[i % 4], m.local(2026, 6, 2, 9 + i // 30, i % 30, 20), "who has the spare keys",
                   words=5, via=i % 2 if g is lake else None)
    return m, lake, twins


@named_run
def story_photos(folder):
    m, lake, twins = _story_mac()
    home = m.write(folder / "home")["home"]
    book = sqlite3.connect(str(home / "Library/Application Support/AddressBook/AddressBook-v22.abcddb"))
    for first, color in (("Ana", RED), ("Ben", GREEN), ("Tess", BLUE), ("Riley", ORANGE)):
        changed = book.execute("UPDATE ZABCDRECORD SET ZTHUMBNAILIMAGEDATA = ? WHERE ZFIRSTNAME = ?",
                               (b"\x01" + png(color, 400, 400), first)).rowcount
        assert changed == 1
    book.commit()
    book.close()
    chat = sqlite3.connect(str(home / "Library/Messages/chat.db"))
    for rowid, name, color in ((lake.chats[1], "lake", PURPLE), (twins[1].chats[0], "twin", ORANGE)):
        image = home / "Library/Messages/Attachments" / (name + ".png")
        image.parent.mkdir(exist_ok=True)
        image.write_bytes(png(color, 200, 200))
        chat.execute("INSERT INTO attachment (guid, created_date, filename) VALUES (?, 1, ?)",
                     (name, "~/Library/Messages/Attachments/" + image.name))
        chat.execute("UPDATE chat SET properties = ? WHERE ROWID = ?",
                     (plistlib.dumps({"groupPhotoGuid": name}, fmt=plistlib.FMT_BINARY), rowid))
    chat.commit()
    chat.close()
    return run_main(folder, home=home, mac=m)


@pytest.fixture
def mac(ran, monkeypatch):
    """Point the photo code at the fake Mac, the way main.py's settings do."""
    run = ran["story_photos"].ok()
    home = run.output.parent / "home"
    monkeypatch.setenv("WRAPPED_ADDRESSBOOK", str(home / "Library/Application Support/AddressBook"))
    monkeypatch.setattr(config, "CHAT_DB_PATH", home / "Library/Messages/chat.db")
    return run


@pytest.mark.runs("story_photos")
def test_everybody_gets_their_own_face(mac):
    S = checked(build_story_data(mac.inputs, df_all=mac.messages))
    assert set(S["photos"]) == {ANA, BEN, TESS}                  # Cy has no photo
    for name, color in ((ANA, RED), (BEN, GREEN), (TESS, BLUE)):
        assert is_color(S["photos"][name], color), name
    assert look(S["photos"][ANA])[:2] == (400, 400)              # #1 may be 640 px, but a 400 px picture is never enlarged
    assert look(S["photos"][BEN])[:2] == (320, 320)
    assert is_color(S["my_photo"], ORANGE)
    assert S["groups"]["top_talker"]["name"] == TESS             # found by the number she uses in groups
    assert is_color(S["groups"]["top_talker"]["photo"], BLUE)
    assert {n: S["initials"][n] for n in (ANA, CY, "Lake House")} == {ANA: "AC", CY: "CL", "Lake House": "LH"}


@pytest.mark.runs("story_photos")
def test_group_photos(mac):
    S = build_story_data(mac.inputs, df_all=mac.messages)
    top = [(g["name"], g["total"], g["photo"]) for g in S["groups"]["top"]]
    assert [t[:2] for t in top] == [("Lake House", 60), ("Family", 12), ("Family", 9), (ANA, 6)]
    assert is_color(top[0][2], PURPLE)                           # set on the other chat row of the same group
    assert top[1][2] is None and is_color(top[2][2], ORANGE) and top[3][2] is None
    assert (S["busiest_day"]["top_kind"], S["busiest_day"]["top_name"]) == ("group", "Lake House")
    assert S["busiest_day"]["top_photo"] == top[0][2]


@pytest.mark.runs("story_photos")
def test_no_photos(mac, monkeypatch):
    import photos
    monkeypatch.setattr(photos, "_query", lambda *a: pytest.fail("looked for photos"))
    monkeypatch.setattr(photos, "_framework", lambda: pytest.fail("looked for photos"))
    S = build_story_data(mac.inputs, df_all=mac.messages, photos=False)
    assert "data:image" not in json.dumps(S) and S["initials"][ANA] == "AC"


@pytest.mark.runs("story_photos")
def test_without_photos_is_the_same_as_never_loading_them(mac):
    full = build_story_data(mac.inputs, df_all=mac.messages)
    assert "data:image" in json.dumps(full)
    assert without_photos(full) == build_story_data(mac.inputs, df_all=mac.messages, photos=False)
    assert full["my_photo"], "the original must stay as it was"


@pytest.mark.runs("story_photos")
@pytest.mark.parametrize("broken", ["load_photos", "load_group_photos", "load_my_photo", "group_chat_rowids"])
def test_a_failing_photo_step_only_costs_the_photos(mac, monkeypatch, broken):
    import photos

    def fail(*_, **__):
        raise RuntimeError("no luck")
    plain = build_story_data(mac.inputs, df_all=mac.messages, photos=False)
    monkeypatch.setattr(photos, broken, fail)
    S = build_story_data(mac.inputs, df_all=mac.messages)
    assert without_photos(S) == plain and S["initials"]


@pytest.mark.runs("story_photos")
def test_no_access_to_contacts_or_messages(mac, monkeypatch, tmp_path):
    monkeypatch.setenv("WRAPPED_ADDRESSBOOK", str(tmp_path / "nowhere"))
    monkeypatch.setattr(config, "CHAT_DB_PATH", tmp_path / "nowhere.db")
    S = build_story_data(mac.inputs, df_all=mac.messages)
    assert S == build_story_data(mac.inputs, df_all=mac.messages, photos=False)


@pytest.mark.runs("story_photos")
def test_pages_with_and_without_photos(mac, tmp_path):
    from story.__main__ import main
    page = generate_story(mac.inputs, df_all=mac.messages)
    S = build_story_data(mac.inputs, df_all=mac.messages)
    assert S["photos"][ANA] in page and len(page) < 2_000_000
    plain = generate_story(mac.inputs, df_all=mac.messages, photos=False)
    inputs, parquet = str(mac.output / "inputs.pkl"), str(mac.output / "data/messages.parquet")
    main(["--fixture", inputs, "--parquet", parquet, "--no-photos", "--out", str(tmp_path / "a.html")])
    (tmp_path / "S.json").write_text(json.dumps(S), encoding="utf-8")
    main(["--data-json", str(tmp_path / "S.json"), "--no-photos", "--out", str(tmp_path / "b.html")])
    for html in (plain, *((tmp_path / n).read_text(encoding="utf-8") for n in ("a.html", "b.html"))):
        assert "base64" not in html and "<img" not in html and "Castellan" in html


@pytest.mark.runs("story_photos")
def test_faces_of_the_long_report(mac):
    kw = add_photos(mac.inputs, mac.messages)
    assert set(kw["photos"]) == {ANA, BEN, TESS} and is_color(kw["top_photo"], RED)
    assert is_color(kw["photos"][ANA], RED) and look(kw["photos"][ANA])[:2] == (160, 160)
    assert look(kw["top_photo"])[:2] == (400, 400) and kw["initials"][CY] == "CL"
    groups = [(g["name"], g["photo"]) for g in kw["top_groups"].to_dict("records")]
    assert [n for n, _ in groups] == ["Lake House", "Family", "Family", ANA]
    assert is_color(groups[0][1], PURPLE) and is_color(groups[2][1], ORANGE)
    assert not isinstance(groups[1][1], str) and not isinstance(groups[3][1], str)
    assert "photo" not in mac.inputs["top_groups"] and "photos" not in mac.inputs      # the inputs stay as they were
    page = generate_report(**kw)
    assert kw["top_photo"] in page and groups[0][1] in page
    assert "base64" not in generate_report(**mac.inputs)


@pytest.mark.runs("story_photos")
@pytest.mark.parametrize("broken", ["load_photos", "load_group_photos", "group_chat_rowids", "initials"])
def test_the_long_report_survives_a_failing_photo_step(mac, monkeypatch, broken):
    import photos

    def fail(*_, **__):
        raise RuntimeError("no luck")
    monkeypatch.setattr(photos, broken, fail)
    kw = add_photos(mac.inputs, mac.messages)
    monkeypatch.undo()
    assert "Castellan" in generate_report(**kw)


# ---------------------------------------------------------------- avatars

def test_avatar():
    S = {"photos": {ANA: "data:image/jpeg;base64,AAAA"}, "initials": {ANA: "AC", BEN: "BO"}}
    assert avatar(S, ANA, "big") == ('<span class="av big"><img decoding="sync" src="data:image/jpeg;base64,AAAA" alt="Ana Castellan" '
                                     'draggable="false"></span>')
    ben = avatar(S, BEN)
    assert ">BO</b>" in ben and 'aria-label="Ben Okoro"' in ben and "<img" not in ben
    assert ben == avatar({}, BEN)                                 # same colour and letters without S
    assert "<img" not in avatar(S, ANA, photo=None)               # a group called like a person
    assert "<b>" not in avatar({}, "<b>Bobby</b>") and "&lt;b&gt;Bobby" in avatar({}, "<b>Bobby</b>")
    assert ".av img" in AVATAR_CSS and "object-fit:cover" in AVATAR_CSS
