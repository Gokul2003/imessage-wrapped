"""Comparisons and a table maker shared by several test files."""
import re
from collections import Counter
from zoneinfo import ZoneInfo

import pandas as pd

ZONE = ZoneInfo("America/Chicago")

UNSAVED = re.compile(r"^(Unsaved (?:·\d{4}|email)).*$")
# Digits and addresses that must never appear in a label
PRIVATE = re.compile(r"\+?\d[\d\s().-]{6,}\d|\S+@\S+\.\w+")


def base(label):
    """'Unsaved ·0142 (2)' -> 'Unsaved ·0142': how two such people are told apart is up to the product."""
    return UNSAVED.sub(r"\1", label)


def people_of(expected):
    return Counter((p["label"], p["total"], p["sent"], p["received"]) for p in expected["people"])


def is_group_label(label, wanted):
    """Whether a label is right for a group of fakemac's expected()['groups']."""
    if wanted["exact"]:
        return label == wanted["label"]
    return bool(label.strip()) and not PRIVATE.search(label)


def check_groups(shown, expected):
    """shown: [(name, total, sent, received)] against every expected group, whatever the order."""
    left = [(g, (g["total"], g["sent"], g["received"])) for g in expected]
    for name, *numbers in shown:
        found = next((x for x in left if x[1] == tuple(numbers) and is_group_label(name, x[0])), None)
        assert found, "unexpected group %r with %s" % (name, numbers)
        left.remove(found)
    return left


def check_invariants(stats):
    """The sums that must hold in every report (SPEC section 3)."""
    d, g = stats["direct"], stats["group"]
    assert stats["total_messages"] == d["total"] + g["total"]
    assert stats["total_sent"] + stats["total_received"] == stats["total_messages"]
    assert d["sent"] + d["received"] == d["total"]
    assert g["sent"] + g["received"] == g["total"]
    assert stats["total_sent"] == d["sent"] + g["sent"]
    assert stats["total_contacts"] == d["people"]
    top = g.get("top") or []
    for x in top:
        assert x["sent"] + x["received"] == x["total"] > 0
    assert [x["total"] for x in top] == sorted((x["total"] for x in top), reverse=True)
    assert len(top) == min(10, g["chats"])
    if g["chats"] <= 10:
        assert sum(x["total"] for x in top) == g["total"]
    else:
        assert sum(x["total"] for x in top) < g["total"]
    b = stats.get("busiest_day")
    if b:
        assert b["count"] == b["direct_count"] + b["group_count"]
        assert b["top_contact_count"] <= b[{"person": "direct_count", "group": "group_count"}[b["top_kind"]]]
    assert 0 <= (stats.get("late_night_pct") or 0) <= 1
    assert all(v >= 0 for v in stats["excluded"].values())


def table(rows):
    """rows: (group or None, person or None, from me, when, text). As contacts.name_conversations returns it."""
    df = pd.DataFrame(rows, columns=["group_name", "contact_name", "is_from_me", "datetime", "text_clean"]).astype(
        {"group_name": object, "contact_name": object})
    when = df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.tz_convert(ZONE)
    group = df["group_name"].notna()
    return df.assign(
        message_id=range(1, len(df) + 1), is_group=group, group_named=group, group_members=group * 2, text=df["text_clean"],
        chat_key=df["group_name"].where(group, df["contact_name"]), contact_id=df["contact_name"], is_attachment_only=False, service="iMessage",
        timestamp=[t.timestamp() for t in when], year=when.dt.year, month=when.dt.month, day_of_week=when.dt.dayofweek, hour=when.dt.hour,
        date=when.dt.date)
