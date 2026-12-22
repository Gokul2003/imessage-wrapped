"""Comparisons shared by several test files."""
import re
from collections import Counter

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
