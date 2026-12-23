#!/usr/bin/env python3
"""Make the example story that ships inside the iPhone app.

    venv/bin/python ios/Tools/make_example.py [OUT.json]

Everybody in it is invented. The history is made up here, message by message, and then counted by the same
code that counts a real one, so the example always has the shape and the arithmetic of a real story.
Same seed, same story. The faces are drawings: Tools/faces/*.svg, turned into small JPEGs by macOS itself.
"""
import base64
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = HERE.parent / "Wrapped/Resources/Example.json"

# Nothing here may look at the real Mac it runs on
_nowhere = tempfile.TemporaryDirectory(prefix="wrapped-example-")
os.environ.update(WRAPPED_DB=f"{_nowhere.name}/none.db", WRAPPED_ADDRESSBOOK=f"{_nowhere.name}/none",
                  WRAPPED_OUTPUT_DIR=f"{_nowhere.name}/output", WRAPPED_TIMEZONE="America/Chicago",
                  WRAPPED_NOW="2026-12-20T23:30:00-06:00")
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from story.data import build_story_data  # noqa: E402

YEAR, LAST = 2026, date(2026, 12, 20)
ZONE = "America/Chicago"
rnd = random.Random(26)

# name: (messages in 2025, messages in 2026, first day in 2026, your share, busiest months)
PEOPLE = {
    "Ana Castellan": (5200, 6100, date(2026, 1, 1), .52, {1: 1.3, 2: 1.2, 5: 1.2, 8: 1.2, 11: 1.1}),
    "Nia Sorensen": (0, 3700, date(2026, 2, 9), .50, {3: 1.7, 4: 2.0, 6: 1.5, 7: 1.3}),
    "Ben Okoro": (3900, 2650, date(2026, 1, 2), .47, {9: 2.2, 10: 2.0}),
    "Zoë Müller": (1500, 1900, date(2026, 1, 3), .55, {7: 1.6, 12: 2.2}),
    "Cy Lindqvist": (900, 1240, date(2026, 1, 2), .44, {6: 1.4}),
    "Eli Marchetti": (640, 780, date(2026, 1, 5), .50, {}),
    "Siobhán O'Dell": (300, 510, date(2026, 1, 8), .58, {}),
    "Omar Quill": (410, 330, date(2026, 1, 9), .49, {}),
    "Coach Fern": (90, 120, date(2026, 1, 20), .40, {8: 2.0, 9: 2.0}),
    "Ivo Petrov": (60, 85, date(2026, 2, 1), .50, {}),
}
# name (None: no name set), members, messages in 2026, how much each of them writes
GROUPS = [
    ("Lake House", 5, 3400, {"me": 5, "Tess Moreau": 8, "Ana Castellan": 5, "Ben Okoro": 4, "Cy Lindqvist": 2, "Zoë Müller": 3}),
    ("Book Club", 4, 1450, {"me": 3, "Tess Moreau": 6, "Zoë Müller": 4, "Siobhán O'Dell": 3, "Eli Marchetti": 1}),
    ("Sunday Soccer", 9, 980, {"me": 2, "Coach Fern": 4, "Ben Okoro": 3, "Omar Quill": 3, "Ivo Petrov": 2}),
    ("Potluck Crew", 6, 610, {"me": 3, "Nia Sorensen": 3, "Tess Moreau": 4, "Eli Marchetti": 2}),
    (None, 3, 340, {"me": 2, "Zoë Müller": 3, "Cy Lindqvist": 2, "Eli Marchetti": 2}),
]
UNNAMED = "Zoë, Cy + Eli"

HOURS = {0: 5, 1: 3, 2: 1.4, 3: .6, 7: 1.5, 8: 3.5, 9: 4, 10: 4, 11: 4.5, 12: 6.5, 13: 5, 14: 4, 15: 4.2, 16: 5, 17: 7,
         18: 8, 19: 9, 20: 11, 21: 14, 22: 12, 23: 8}
LINES = """are we still on for tonight
the blue kettle works again
I left the keys under the plant
that soup was excellent
can you send the address again
who is bringing the big cooler
I will be there in ten minutes
the train was early for once
look at this tiny umbrella
we should do this every month
did the package arrive
I found your other glove
the garden looks amazing today
save me a seat by the window
what was the name of that film
I made too much pasta again
it is raining sideways here
the dog says hello
let me check the calendar
that playlist is perfect
good luck with the presentation
my phone thinks it is Tuesday
pancakes or waffles
I have a theory about the lamp
the museum is free on Thursday
see you at the usual corner
tell me everything
this queue is a small novel
we need a better group name
I am bringing the good snacks""".split("\n")
SAYINGS = {"fair enough": 9, "no worries": 7, "say less": 5, "running late": 4, "snack time": 3}
EMOJI = {"😂": 30, "❤️": 15, "🙏": 9, "🔥": 7, "👀": 5, "🥹": 3, "🎉": 3, "✨": 2}


def pick(weights):
    return rnd.choices(list(weights), list(weights.values()))[0]


def text(mine):
    """One message. Your sayings and most of the emoji are only in yours."""
    r = rnd.random()
    if mine and r < .055:
        said = pick(SAYINGS)
        return rnd.choice([said, said, f"{said} haha", f"ok {said}"])
    line = rnd.choice(LINES)
    if r < (.16 if mine else .10):
        return f"{line} {pick(EMOJI)}"
    if mine and r < .19:
        return pick(EMOJI)
    return line


def days_for(first, last, months, n):
    """n days between first and last, more of them in the months with a weight above one."""
    every = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    return rnd.choices(every, [months.get(d.month, 1) * (1.25 if d.weekday() in (4, 5, 6) else 1) for d in every], k=n)


ROWS = []


def talk(day, n, senders, make, hour=None):
    """A stretch of conversation: n messages, quick replies, you a little quicker than the rest."""
    at = datetime(day.year, day.month, day.day, hour if hour is not None else pick(HOURS), rnd.randrange(60), rnd.randrange(60))
    who = pick(senders)
    for _ in range(n):
        ROWS.append(make(who, at))
        after = pick(senders)
        if rnd.random() < .72 and len(senders) > 1:          # mostly back and forth
            while after == who:
                after = pick(senders)
        typical = 34 if after == "me" else 61
        at += timedelta(seconds=max(3, int(math.exp(rnd.gauss(math.log(typical if after != who else 14), .8)))))
        who = after


def direct(name, share):
    return {"me": share, name: 1 - share}, lambda who, at: dict(
        is_group=False, chat_key=f"direct:{name}", contact_name=name, group_name=None, group_named=False, group_members=0,
        is_from_me=int(who == "me"), at=at)


def history():
    for name, (before, now, first, share, months) in PEOPLE.items():
        senders, make = direct(name, share)
        for total, a, b in ((before, date(2025, 1, 3), date(2025, 12, 30)), (now, first, LAST)):
            left = total
            while left > 0:
                n = min(left, rnd.choice((3, 5, 8, 12, 18, 25)))
                talk(days_for(a, b, months if a.year == YEAR else {}, 1)[0], n, senders, make)
                left -= n
    # A long run of days with the same friend, still going on the last day
    senders, make = direct("Ana Castellan", .5)
    for i in range(94):
        day = LAST - timedelta(days=i)
        for who, minute in (("Ana Castellan", 2), ("me", 9)):
            ROWS.append(make(who, datetime(day.year, day.month, day.day, 8, minute, rnd.randrange(60))))
    for name, members, total, voices in GROUPS:
        label = name or UNNAMED

        def make(who, at, label=label, named=bool(name), members=members):
            return dict(is_group=True, chat_key=f"group:{label}", contact_name=None if who == "me" else who, group_name=label,
                        group_named=named, group_members=members, is_from_me=int(who == "me"), at=at)
        left = total
        while left > 0:
            n = min(left, rnd.choice((4, 7, 11, 16)))
            talk(days_for(date(2026, 1, 4), LAST, {7: 1.8} if name == "Lake House" else {}, 1)[0], n, voices, make)
            left -= n
        if name == "Lake House":                             # the day everybody was planning the trip
            talk(date(2026, 7, 11), 260, voices, make, hour=15)
    talk(date(2026, 7, 11), 90, direct("Nia Sorensen", .5)[0], direct("Nia Sorensen", .5)[1], hour=12)


def frame():
    history()
    df = pd.DataFrame(ROWS)
    df = df[df["at"].dt.date <= LAST].sort_values("at", kind="stable").reset_index(drop=True)
    df["datetime"] = df.pop("at").dt.tz_localize(ZONE, ambiguous=True, nonexistent="shift_forward")
    df["text"] = [text(bool(m)) for m in df["is_from_me"]]
    df["text_clean"] = df["text"]
    df["contact_id"] = None
    df["message_id"] = range(len(df))
    df["year"], df["month"], df["hour"] = df["datetime"].dt.year, df["datetime"].dt.month, df["datetime"].dt.hour
    df["day_of_week"], df["date"] = df["datetime"].dt.day_of_week, df["datetime"].dt.date
    return df


# ---------------------------------------------------------------- faces

FACES = {"Ana Castellan": ("ana", 640), "Nia Sorensen": ("nia", 640), "Ben Okoro": ("ben", 320), "Zoë Müller": ("zoe", 320),
         "Cy Lindqvist": ("cy", 320), "Tess Moreau": ("tess", 320), "Lake House": ("lake", 240)}


def pictures():
    """{name: a drawing as a JPEG data URI}, the form in which photos travel."""
    with tempfile.TemporaryDirectory() as tmp:
        words = [w for name, size in FACES.values() for w in (str(HERE / f"faces/{name}.svg"), f"{tmp}/{name}.png", str(size))]
        subprocess.run(["swift", str(HERE / "render_svg.swift"), *words], check=True)
        out = {}
        for who, (name, _) in FACES.items():
            subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "72", f"{tmp}/{name}.png", "--out", f"{tmp}/{name}.jpg"],
                           check=True, stdout=subprocess.DEVNULL)
            out[who] = "data:image/jpeg;base64," + base64.b64encode(Path(f"{tmp}/{name}.jpg").read_bytes()).decode("ascii")
        return out


def add_faces(S):
    drawn = pictures()
    S["photos"] = {n: p for n, p in drawn.items() if n in S["initials"] and n != "Lake House"}
    for group in S["groups"]["top"]:
        group["photo"] = drawn.get(group["name"])
    if S["groups"]["top_talker"]:
        S["groups"]["top_talker"]["photo"] = drawn.get(S["groups"]["top_talker"]["name"])
    S["busiest_day"]["top_photo"] = drawn.get(S["busiest_day"]["top_name"])


def main(argv):
    df = frame()
    S = build_story_data({"year_mode": True, "focus_year": YEAR}, df=df, df_all=df, photos=False)
    missing = [k for k, v in S.items() if v is None and k != "my_photo"]
    if missing:
        sys.exit(f"The example has no {', '.join(missing)}: every card must have something to show")
    if "--no-faces" not in argv:
        add_faces(S)
    argv = [a for a in argv if not a.startswith("--")]
    out = Path(argv[0]) if argv else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(S, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB): {S['total']:,} invented messages")


if __name__ == "__main__":
    main(sys.argv[1:])
