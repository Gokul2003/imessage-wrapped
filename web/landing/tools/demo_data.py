"""The demo year: one invented person's 2026, as the story's data dict S.

Everything here is made up. A small seeded simulation deals out messages per day, per conversation and
per hour, and every number in S is then counted from that, so totals, shares, leaders and streaks agree
with each other the way a real history's would. Same seed, same year. Standard library only.

    python demo_data.py demo.json
"""
import datetime as dt
import json
import random
import sys

import faces

FIRST, LAST = dt.date(2026, 1, 1), dt.date(2026, 12, 22)
DAYS = (LAST - FIRST).days + 1
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
WEEKDAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()

# messages a day in each month, your share, chance of a silent day
PEOPLE = {
    "Theo":    ([44, 40, 24, 22, 45, 47, 45, 30, 26, 25, 24, 26], .52, .03),
    "Juno":    ([0, 0, 0, 3, 9, 16, 24, 38, 46, 49, 47, 41], .49, .05),
    "Mom":     ([14, 13, 15, 14, 16, 15, 17, 16, 15, 17, 19, 22], .38, .06),
    "Kofi":    ([16, 19, 33, 34, 14, 12, 11, 9, 9, 8, 10, 9], .47, .18),
    "Beatriz": ([9, 8, 8, 9, 10, 12, 9, 7, 8, 9, 8, 10], .51, .25),
    "Wren":    ([7, 6, 5, 6, 5, 8, 9, 6, 5, 4, 5, 6], .55, .35),
}
SMALL = 41                                  # everybody else you texted one-on-one
GROUPS = {
    "Soup Club":                    ([22, 20, 24, 21, 26, 34, 29, 22, 27, 33, 30, 28], .27, 6, True),
    "Kofi, Otis, Wren + 2 more":    ([12, 9, 11, 10, 12, 14, 16, 9, 8, 7, 9, 10], .24, 5, False),
    "Fantasy Football (No Crying)": ([6, 2, 0, 0, 0, 0, 1, 14, 26, 24, 23, 20], .15, 11, True),
    "Family":                       ([6, 5, 6, 7, 6, 6, 7, 6, 6, 7, 10, 13], .19, 4, True),
    "Apartment 4B":                 ([5, 6, 5, 5, 6, 5, 4, 8, 6, 5, 5, 4], .31, 3, True),
}
SMALL_GROUPS = 22
# hour of the day, midnight first: you are up late, they mostly are not
YOURS = [92, 88, 61, 33, 6, 3, 4, 9, 20, 28, 33, 36, 40, 38, 34, 33, 36, 42, 48, 54, 60, 70, 82, 90]
THEIRS = [52, 38, 22, 10, 3, 3, 8, 20, 34, 40, 44, 47, 52, 48, 44, 44, 48, 56, 64, 70, 76, 80, 78, 66]
SPIKE = dt.date(2026, 6, 27)                # the day of the Soup Club cook-off
STREAK = (dt.date(2026, 7, 5), LAST)        # with Mom, both of you, every day


def build(seed=2026):
    rnd = random.Random(seed)

    def noisy(mean):
        return max(0, round(rnd.gauss(mean, mean * .42 + 1))) if mean else 0

    days = [FIRST + dt.timedelta(i) for i in range(DAYS)]
    log = {}                                # (kind, name) -> [(day, sent, received)]

    def deal(kind, name, rate, share, quiet):
        rows = []
        for d in days:
            n = 0 if rnd.random() < quiet else noisy(rate[d.month - 1] * (1.18 if d.weekday() > 4 else .94))
            if d == SPIKE:
                n = n * 2 + (611 if name == "Soup Club" else 4)
            sent = sum(rnd.random() < share for _ in range(n))
            if name == "Mom" and STREAK[0] <= d <= STREAK[1]:
                sent, n = max(sent, 1), max(n, max(sent, 1) + 1)
            elif name == "Mom" and d == STREAK[0] - dt.timedelta(1):
                sent, n = 0, 0
            rows.append((d, sent, n - sent))
        log[kind, name] = rows

    for name, (rate, share, quiet) in PEOPLE.items():
        deal("direct", name, rate, share, quiet)
    for i in range(SMALL):
        deal("direct", f"small {i}", [rnd.choice((0, .3, .6, 1.1)) for _ in range(12)], .48, .6)
    for name, (rate, share, _, _) in GROUPS.items():
        deal("group", name, rate, share, .1)
    for i in range(SMALL_GROUPS):
        deal("group", f"small {i}", [rnd.choice((0, .4, .9, 1.6)) for _ in range(12)], .2, .6)

    def total(rows):
        return sum(s + r for _, s, r in rows)

    # Juno arrives on a day in April, not at midnight on the first
    log["direct", "Juno"] = [(d, s, r) if d >= dt.date(2026, 4, 9) else (d, 0, 0) for d, s, r in log["direct", "Juno"]]
    log = {k: v for k, v in log.items() if total(v)}
    direct = {n: r for (k, n), r in log.items() if k == "direct"}
    groups = {n: r for (k, n), r in log.items() if k == "group"}
    sums = {k: (sum(s for r in g.values() for _, s, _ in r), sum(x for r in g.values() for _, _, x in r)) for k, g in (("direct", direct), ("group", groups))}
    d_total, g_total = sum(sums["direct"]), sum(sums["group"])
    everything = d_total + g_total
    sent, received = sums["direct"][0] + sums["group"][0], sums["direct"][1] + sums["group"][1]

    ranked = sorted(direct, key=lambda n: -total(direct[n]))
    assert not any(n.startswith("small") for n in ranked[:6])
    people = [{"name": n, "total": total(direct[n]), "sent": sum(s for _, s, _ in direct[n]), "received": sum(r for _, _, r in direct[n]),
               "share": round(total(direct[n]) / d_total, 3)} for n in ranked[:5]]

    periods = []
    for m in range(1, 13):
        month = {n: sum(s + r for d, s, r in rows if d.month == m) for n, rows in direct.items()}
        lead = max(month, key=month.get)
        periods.append({"label": MONTHS[m - 1], "name": lead, "count": month[lead], "total": sum(month.values())})

    def streak(rows):
        best, run, end = 0, 0, None
        for d, s, r in rows:
            run = run + 1 if s and r else 0
            if run > best:
                best, end = run, d
        return best, end
    longest = max(direct, key=lambda n: streak(direct[n])[0])
    length, end = streak(direct[longest])

    per_day = {d: [0, 0] for d in days}
    for i, g in enumerate((direct, groups)):
        for rows in g.values():
            for d, s, r in rows:
                per_day[d][i] += s + r
    big = max(per_day, key=lambda d: sum(per_day[d]))
    top_kind, top_name = max(log, key=lambda k: next(s + r for d, s, r in log[k] if d == big))
    top_count = next(s + r for d, s, r in log[top_kind, top_name] if d == big)

    def spread(n, weights):
        w, out = sum(weights), []
        for x in weights:
            out.append(round(n * x / w * rnd.uniform(.95, 1.05)))
        out[20] += n - sum(out)
        return out
    mine, theirs = spread(sent, YOURS), spread(received, THEIRS)
    hours = [a + b for a, b in zip(mine, theirs)]
    late_sent = sum(mine[:4])
    weekday = max(range(7), key=lambda w: sum(sum(v) for d, v in per_day.items() if d.weekday() == w))

    words = round(sent * 7.2)
    juno = direct["Juno"]
    begun = next(d for d, s, r in juno if s + r)
    no1 = people[0]
    photo = {"Theo": faces.theo(), "Juno": faces.juno(), "Mom": faces.mom(), "Kofi": faces.kofi(), "Wren": faces.wren(), "Otis": faces.otis()}
    group_photo = {"Soup Club": faces.soup(), "Fantasy Football (No Crying)": faces.ball()}
    top_groups = [{"name": n, "named": GROUPS[n][3], "total": total(groups[n]), "sent": sum(s for _, s, _ in groups[n]),
                   "received": sum(r for _, _, r in groups[n]), "members": GROUPS[n][2],
                   "your_share": round(sum(s for _, s, _ in groups[n]) / total(groups[n]), 3), "photo": group_photo.get(n)}
                  for n in sorted((g for g in groups if g in GROUPS), key=lambda n: -total(groups[n]))]
    otis = round(sums["group"][1] * .22)
    guess = [ranked[0]] + ranked[1:4]
    rnd.shuffle(guess)
    active = sum(1 for v in per_day.values() if sum(v))
    S = {
        "mode": "year", "year": 2026, "period_label": "2026", "through": "Dec 22", "partial": True,
        "first_date": FIRST.isoformat(), "last_date": LAST.isoformat(), "days_in_range": DAYS,
        "total": everything, "sent": sent, "received": received, "people_count": len(direct),
        "avg_per_day": round(everything / DAYS, 1), "active_days": active, "words_sent": words, "novels": round(words / 80_000, 1),
        "direct": {"total": d_total, "sent": sums["direct"][0], "received": sums["direct"][1], "people": len(direct)},
        "groups": {"total": g_total, "sent": sums["group"][0], "received": sums["group"][1], "count": len(groups),
                   "your_share": round(sums["group"][0] / g_total, 3), "top": top_groups,
                   "top_talker": {"name": "Otis", "count": otis, "chats": 7, "photo": photo["Otis"]}},
        "top_people": people,
        "guess": {"options": guess, "answer": ranked[0]},
        "number_one": {"name": no1["name"], "total": no1["total"], "share": no1["share"], "per_day": round(no1["total"] / DAYS, 1),
                       "periods_at_top": sum(p["name"] == no1["name"] for p in periods), "periods_total": 12, "period_word": "months",
                       "first_date": "2021-02-11"},
        "periods": {"unit": "month", "items": periods, "busiest_label": max(periods, key=lambda p: p["total"])["label"],
                    "distinct_leaders": len({p["name"] for p in periods})},
        "newcomer": {"name": "Juno", "before": 0, "now": total(juno), "ever_before": 0, "first_date": begun.isoformat(),
                     "per_day": round(total(juno) / ((LAST - begun).days + 1), 1), "before_label": "2025", "now_label": "2026",
                     "comparable_note": "Jan 1–Dec 22 of each year"},
        "streak": {"name": longest, "days": length, "start": (end - dt.timedelta(length - 1)).isoformat(), "end": end.isoformat(), "ongoing": end == LAST},
        "busiest_day": {"date": big.isoformat(), "weekday": WEEKDAYS[big.weekday()], "count": sum(per_day[big]),
                        "direct_count": per_day[big][0], "group_count": per_day[big][1], "top_kind": "group" if top_kind == "group" else "person",
                        "top_name": top_name, "top_count": top_count, "top_photo": group_photo.get(top_name) if top_kind == "group" else photo.get(top_name),
                        "times_average": round(sum(per_day[big]) * DAYS / everything, 1), "per_waking_minute": round(sum(per_day[big]) / 960, 1)},
        "clock": {"hours": hours, "peak_hour": hours.index(max(hours)), "late_night_share": round(sum(hours[:4]) / everything, 3),
                  "late_night_count": sum(hours[:4]), "peak_weekday": WEEKDAYS[weekday]},
        "reply": {"you_sec": 74, "them_sec": 58, "you_n": round(sums["direct"][0] * .52), "them_n": round(sums["direct"][1] * .5),
                  "fastest": {"name": "Juno", "sec": 21, "n": round(sum(s for _, s, _ in juno) * .55)}},
        "emoji": {"top": [{"e": "😭", "n": 1204}, {"e": "💀", "n": 611}, {"e": "🫶", "n": 302}, {"e": "🍜", "n": 188}, {"e": "🙃", "n": 141}],
                  "unit": "texts", "total": 3917, "distinct": 97, "scope": "sent"},
        "phrases": [{"text": "wait what", "n": 218}, {"text": "running late", "n": 164}, {"text": "i'm outside", "n": 97},
                    {"text": "ok but hear me out", "n": 58}, {"text": "five more minutes", "n": 41}],
        "persona": {"id": "nightowl", "title": "The Night Owl",
                    "line": f"{100 * late_sent / sent:.0f}% of the texts you send go out between midnight and 4 AM.",
                    "evidence": [f"{late_sent:,} texts sent midnight to 4 AM", f"{sent:,} sent, groups included",
                                 f"You texted on {active} of {DAYS} days"],
                    "rule": "A playful label, not a test.", "scope": "the texts you sent, group chats included"},
        "photos": photo,
        "initials": {"Theo": "T", "Juno": "J", "Mom": "M", "Kofi": "K", "Beatriz": "B", "Wren": "W", "Otis": "O",
                     "Soup Club": "SC", "Kofi, Otis, Wren + 2 more": "KO", "Fantasy Football (No Crying)": "FF", "Family": "F", "Apartment 4B": "A4"},
        "my_photo": None,
    }
    check(S)
    return S


def check(S):
    d, g = S["direct"], S["groups"]
    assert S["total"] == d["total"] + g["total"] == S["sent"] + S["received"] == sum(S["clock"]["hours"])
    assert d["total"] == d["sent"] + d["received"] == sum(p["total"] for p in S["periods"]["items"])
    assert g["total"] == g["sent"] + g["received"] >= sum(x["total"] for x in g["top"])
    assert all(x["total"] == x["sent"] + x["received"] for x in S["top_people"] + g["top"])
    assert S["busiest_day"]["count"] == S["busiest_day"]["direct_count"] + S["busiest_day"]["group_count"]
    assert g["top_talker"]["count"] < g["received"] and S["guess"]["answer"] in S["guess"]["options"]


if __name__ == "__main__":
    s = build()
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False)
    print(json.dumps({k: v for k, v in s.items() if k in ("total", "sent", "direct", "avg_per_day", "novels", "number_one", "newcomer", "streak", "persona", "reply")}, indent=1, ensure_ascii=False))
    print([(p["label"], p["name"], p["count"]) for p in s["periods"]["items"]], [(p["name"], p["total"]) for p in s["top_people"]],
          [(x["name"], x["total"]) for x in s["groups"]["top"]], {k: v for k, v in s["busiest_day"].items() if k != "top_photo"}, s["clock"]["hours"], sep="\n")
