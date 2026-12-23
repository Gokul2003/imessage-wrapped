#!/usr/bin/env python3
"""Writes ios/WrappedTests/Histories.deflate: small invented histories, and the stories that the Mac makes of them.

    venv/bin/python ios/Tools/make_histories.py [OUT.deflate [HOW_MANY]]
    venv/bin/python ios/Tools/make_histories.py --check       # does the program still count them like this?

ios/WrappedTests/CountingTests.swift counts the same messages in Swift and compares every number. They are made to be nasty: clock changes,
groups with the same name, strangers, second copies, odd texts. tests/test_ios_app.py fails when the program counts them in another way than
it says here: then change ios/Wrapped/Counting too, and run this again.

There are three kinds. "known": the source says everything, like the database of a Mac. "named": like Shortcuts gives it on an iPhone, where
nothing says which texts are yours, but they carry your name. "blank": the same without a card of your own, so your texts have no name.
"""
import json
import os
import random
import re
import sys
import tempfile
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "ios/WrappedTests/Histories.deflate"
if __name__ == "__main__":
    # Nothing here may look at the real Mac it runs on
    _nowhere = tempfile.TemporaryDirectory(prefix="wrapped-histories-")
    os.environ.update(WRAPPED_DB=f"{_nowhere.name}/none.db", WRAPPED_ADDRESSBOOK=f"{_nowhere.name}/none", WRAPPED_OUTPUT_DIR=f"{_nowhere.name}/output")
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

import contacts  # noqa: E402
import extract  # noqa: E402
from analysis.summary import build_stats, split_direct_group  # noqa: E402
from analysis.temporal import get_longest_streaks  # noqa: E402
from story.data import build_story_data  # noqa: E402

YOU = "Riley Example"
PEOPLE = ["Ana Cruz", "Ana Lopez", "Ben Ode", "Chloé Dupont", "Дмитрий Орлов", "山田 花子", "zoë", "Sam O'Neil", "Émile", "Jo", "Lake", "Ben @ Work"]
STRANGERS = ["+1 (202) 555-0143", "+12025550187", "202-555-0111", "24273", "+44 7700 900123", "stranger@example.com", "urn:biz:example"]
GROUPS = ["Family", "Family", "Lake", "Book Club 📚", "Ana Cruz", "call +1 202 555 0143", ""]
ZONES = ["America/Chicago", "America/Toronto", "Europe/London", "Asia/Kolkata", "Australia/Lord_Howe", "UTC"]
ORDINARY = """ok sure see you at eight that was so funny maybe tomorrow we should go to the lake dinner is ready call me when home fair enough no worries say
less running late i think so sounds good what time works for you haha""".split()
ODD = ["\ufffc", "\ufffcLook at this", " \n ok \u2028", "don’t can't y'all's", "well-known 3.5 snake_case", "see https://example.com/a?b=c now", "xWWW.example.com y",
       "www. nothing http:// there", "😂😂 ok", "👍🏽 and 👍", "❤ ❤️", "👨‍👩‍👧 🏳️‍🌈 🇫🇷 1️⃣", "© 2026 ™️ #1", "🏽", "駅で会おう", "नमस्ते दोस्त", "½ of ²", "Liked “ok”", "Loved “Titanic” so much",
       "👍 to “ok”", 'Reacted 🎉 to "see you"', "Removed a heart from “ok”", "Loved an image", "Loved that movie", "Emphasized 2 photos", "''", "I'LL be THERE", "Tell Ana hi", "🎉",
       "e\u0301te\u0301 naïve", "a.b.c me@example.com", "\u200b", "ok\ufe0f", "😂\ufe0f", "☺︎ ☺"]


# ---------------------------------------------------------------- inventing

def invent(seed):
    rnd = random.Random(seed)
    kind, zone = ("known", "named", "blank")[seed % 3], ZoneInfo(ZONES[seed % len(ZONES)])
    others = rnd.sample(PEOPLE, rnd.randint(1, 7)) + rnd.sample(STRANGERS, rnd.randint(0, 4))
    chats = [dict(chat=name, group=False, key=None, members=None, writers=[None if is_number(name) else name], weight=rnd.random() ** 3 + .02,
                  yours=rnd.choice([0, .02, .3, .5, .5, .7, 1])) for name in others]
    for i, name in enumerate(rnd.sample(GROUPS, rnd.randint(0, 4))):
        who = [None if is_number(n) else n for n in rnd.sample(others, min(len(others), rnd.randint(1, 5)))]
        # Shortcuts knows a group by its name only, and calls one without a name after its people
        shown = name or " & ".join(n.split()[0] if n else "Maybe" for n in who[:2])
        chats.append(dict(chat=name if kind == "known" else shown, group=True, key=f"group:{i}", members=who, writers=who, weight=rnd.random() ** 2 + .05, yours=rnd.choice([0, .2, .5])))
    now = datetime(2026, 12, rnd.choice([5, 20, 31]), 18, tzinfo=zone)
    days = rnd.choice([1, 5, 40, 300, 640])
    # Days that are easy to get wrong
    corners = [d for d in (datetime(2026, 1, 1, tzinfo=zone), datetime(2026, 3, 8, 3, tzinfo=zone), datetime(2026, 11, 1, 2, tzinfo=zone), datetime(2026, 10, 25, 2, tzinfo=zone),
                           datetime(2025, 2, 28, 23, 59, tzinfo=zone)) if days > 200]
    messages = []
    for _ in range(rnd.choice([1, 3, 30, 120, 260])):
        chat = rnd.choices(chats, [c["weight"] for c in chats])[0]
        at = rnd.choice(corners) if corners and rnd.random() < .15 else now - timedelta(days=rnd.random() ** 1.5 * days)
        at = int(at.timestamp() * 1000) + rnd.randint(-5_000_000, 100_000)
        for _ in range(rnd.choice([1, 1, 2, 5])):
            me = rnd.random() < chat["yours"]
            text = rnd.choice(ODD) if rnd.random() < .3 else " ".join(rnd.choices(ORDINARY, k=rnd.randint(1, 9)))
            one = dict(at=at, text=text, sender=None if me else rnd.choice(chat["writers"]), me=me, chat=chat["chat"], key=chat["key"], group=chat["group"], members=chat["members"],
                       service=rnd.choice(["iMessage", "iMessage", "SMS", "RCS", None]))
            messages.append(one)
            if one["service"] and rnd.random() < .1:
                messages.append({**one, "at": at + 1000 * rnd.choice([0, 30, 119, 121, 3500, 3700]), "service": rnd.choice(["iMessage", "SMS", "RCS"])})
            at += 1000 * rnd.choice([0, 1, 7, 40, 600, 50_000, 86_400]) + rnd.randint(0, 999)
    if kind != "known":
        for m in messages:
            m.update(at=m["at"] // 1000 * 1000, sender=(YOU if kind == "named" else None) if m["me"] else m["sender"], me=None, key=None, group=None, members=None)
    messages.sort(key=lambda m: m["at"])
    return dict(name=f"{kind} {seed}", zone=zone.key, now=int(now.timestamp() * 1000), messages=messages)


def invent_a_long_one(kind):
    """Enough texts for sayings, a persona, somebody new and somebody who answers fast."""
    rnd, zone = random.Random(kind), ZoneInfo("America/Chicago")
    sayings, theirs = ["say less", "fair enough", "running late", "snack time", "sounds like a plan", "Lake Tahoe trip"], ["no worries", "good point", "fair enough"]
    people = dict(zip(PEOPLE[:8], [.34, .2, .14, .1, .08, .06, .05, .03]))
    messages, start = [], datetime(2025, 1, 3, 9, tzinfo=zone)
    for day in range(700):
        for name in rnd.choices(list(people), list(people.values()), k=rnd.choice([1, 2, 3, 5])):
            new = name == "Ben Ode"         # Not a word before the summer of 2026
            if new and day < 520:
                continue
            at = int((start + timedelta(days=day, minutes=rnd.randint(0, 900))).timestamp() * 1000)
            for i in range(rnd.randint(8, 14) if new else rnd.randint(1, 4)):
                me = i % 2 == 1 if rnd.random() < .9 else rnd.random() < .5
                words = rnd.choices(ORDINARY[:26], k=rnd.randint(1, 5))
                if rnd.random() < (.3 if me else .1):
                    words.insert(rnd.randint(0, len(words)), rnd.choice(sayings if me else theirs))
                messages.append(dict(at=at, text=" ".join(words) + rnd.choice(["", "", "!", " 😂"]), sender=None if me else name, me=me, chat=name, key=None, group=False, members=None, service="iMessage"))
                at += 1000 * rnd.randint(5, 90 if me else 400)
    if kind != "known":
        for m in messages:
            m.update(sender=(YOU if kind == "named" else None) if m["me"] else m["sender"], me=None, group=None)
    messages.sort(key=lambda m: m["at"])
    now = datetime(2026, 12, 4, 18, tzinfo=zone)
    return dict(name=f"{kind}, long", zone=zone.key, now=int(now.timestamp() * 1000), messages=messages)


# ---------------------------------------------------------------- counting, with the code of the program

def is_number(name):
    return bool(re.fullmatch(r"\S+@\S+\.\S+|urn:.*|[+\d\s().-]+", name))


def is_tapback(text):
    bare = extract.INVISIBLE_RE.sub("", text.replace(extract.ATTACHMENT_CHAR, "").strip())
    return bool(extract.PLAINTEXT_REACTION_RE.fullmatch(bare))


def work_out(messages):
    """What an iPhone does not say: which texts are yours, and what a group is. The same rules as in Sorter.swift."""
    names, texts, votes = defaultdict(set), Counter(), Counter()
    for m in messages:
        if m["me"] is None:
            name = "" if is_number(m["sender"] or "") else m["sender"] or ""
            names[m["chat"]].add(name)
            texts[name] += 1
    for chat, who in names.items():
        others = who - {chat, ""} if is_number(chat) else who - {chat} if chat in who else set()
        if len(others) == 1:
            votes.update(others)
    you = min(votes, key=lambda n: (-votes[n], -texts[n], n), default=None)
    out, others, strangers = [], defaultdict(set), set()
    for m in messages:
        me = m["me"]
        if me is None:
            me = m["sender"] == you if you else None if is_number(m["chat"]) else not m["sender"]
        if me is False:
            others[m["chat"]].add(m["sender"]) if m["sender"] else strangers.add(m["chat"])
        if me is not None:
            out.append({**m, "me": me})
    for m in out:
        chat = m["chat"]
        if m["group"] is None:
            m["group"] = bool(others[chat] - {chat}) or (chat in strangers and not is_number(chat))
            if chat in others[chat] and (m["me"] or m["sender"] == chat):
                m["group"] = False
            m["key"] = f"group:{chat}" if m["group"] else None
    return out


def counted(history):
    """The rows of story/data.py."""
    extract.TIMEZONE = history["zone"]
    messages = work_out([m for m in history["messages"] if m["at"] <= history["now"] and not is_tapback(m["text"])])
    if not messages:
        return None
    # A handle for everybody: names are only names here
    mappings, groups = {}, {}

    def handle(name, number=None):
        key = f"of {name}" if name else number
        if key:
            mappings[key] = name or number
        return key
    rows = []
    for i, m in enumerate(messages):
        if m["group"]:
            who = {handle(n, f"?{j}") for j, n in enumerate(m["members"])} if m["members"] else {handle(m["sender"])} - {None} if not m["me"] else set()
            groups[m["key"]] = extract.Group(m["chat"] or None, groups[m["key"]].members | who if m["key"] in groups else who)
        other = None if m["group"] else handle(None, m["chat"]) if is_number(m["chat"]) else handle(m["chat"])
        rows.append(dict(message_id=i, is_group=m["group"], chat_key=m["key"] if m["group"] else "direct:" + contacts.normalize_handle(other), is_from_me=int(m["me"]), text=m["text"],
                         contact_id=other or (None if m["me"] else handle(m["sender"])), service=m["service"], unix_ms=m["at"]))
    df = pd.DataFrame(rows).astype({"contact_id": object, "service": object})
    df["text_clean"] = df["text"].str.replace(extract.ATTACHMENT_CHAR, "", regex=False).str.strip()
    df = df.sort_values(["unix_ms", "message_id"], kind="stable")
    df = df[~df["message_id"].isin(extract._second_copies(df, contacts.identify_people(mappings)))]
    df, _ = contacts.name_conversations(extract._add_time_columns(df.reset_index(drop=True)), groups, mappings)
    return df


def stories(history):
    """{"2026": S, "all": S}. A period without a message is not there."""
    ever, out = counted(history), {}
    if ever is None or ever.empty:
        return out
    for name, df in (("2026", ever[ever["year"] == 2026]), ("all", ever)):
        if len(df):
            stats = build_stats(df, "year" if name == "2026" else "all", focus_year=2026, streaks=get_longest_streaks(split_direct_group(df)[0]))
            S = build_story_data({"stats": stats, "year_mode": name == "2026", "focus_year": 2026}, df_all=ever, photos=False)
            out[name] = {k: v for k, v in S.items() if k not in ("photos", "initials")}
    return out


def read(file=FILE):
    return json.loads(zlib.decompress(Path(file).read_bytes(), -15))


def check():
    """Ends with an error when the program counts something in another way than it says in the file."""
    wrong = []
    for history in read():
        now = json.loads(json.dumps(stories(history)))
        for period in sorted({*now, *history["stories"]}):
            a, b = now.get(period) or {}, history["stories"].get(period) or {}
            wrong += [f"{history['name']}, {period}: {key} is {a.get(key)}, not {b.get(key)}" for key in sorted({*a, *b}) if a.get(key) != b.get(key)]
    sys.exit("\n".join(wrong) or None)


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check()
    out, many = Path(sys.argv[1]) if len(sys.argv) > 1 else FILE, int(sys.argv[2]) if len(sys.argv) > 2 else 36
    histories = [invent(seed) for seed in range(many)] + [invent_a_long_one(kind) for kind in ("known", "blank")]
    for history in histories:
        history["stories"] = stories(history)
    squeeze = zlib.compressobj(9, zlib.DEFLATED, -15)       # Without a header: that is what Foundation calls zlib
    out.write_bytes(squeeze.compress(json.dumps(histories, ensure_ascii=False, separators=(",", ":")).encode()) + squeeze.flush())
    print(f"{out}: {len(histories)} histories, {sum(len(h['messages']) for h in histories):,} messages, {out.stat().st_size / 1e3:.0f} KB")
    for part in ("newcomer", "phrases", "persona", "reply", "groups", "streak"):
        print(f"  {part}: in {sum(bool(S.get(part)) for h in histories for S in h['stories'].values())} of {sum(len(h['stories']) for h in histories)} stories")
