"""Small, lopsided and empty-ish histories: a new phone, one friend, only groups, only photos."""
from datetime import timedelta

import pytest

from checks import check_invariants
from conftest import named_run, run_main
from fakemac import ME, OBJ, FakeMac


def world():
    m = FakeMac()
    return m, m.saved("Ana", "Castellan", "+12025550101"), m.saved("Ben", "Okoro", "+12025550102")


def one_group_message(m, ana, ben):
    m.send(m.group("Lake House", [ana, ben]), ana, m.local(2026, 6, 1, 10), "hello there")


def two_messages(m, ana, ben):
    c = m.direct(ana)
    m.send(c, ana, m.local(2026, 6, 1, 10), "hello there")
    m.send(c, ME, m.local(2026, 6, 1, 10, 1), "hello back")


def only_groups(m, ana, ben):
    g, h = m.group("Lake House", [ana, ben]), m.group(None, [ana, ben])
    for i in range(30):
        m.send(g, (ME, ana, ben)[i % 3], m.local(2026, 5, 1 + i // 2, 10, i), "see you at the pier")
    for i in range(6):
        m.send(h, (ME, ana, ana)[i % 3], m.local(2025, 5, 1 + i, 10, i), "older group")
    m.send(h, ben, m.local(2025, 5, 20), "older group")


def only_direct(m, ana, ben):
    for p, n in ((ana, 30), (ben, 11)):
        c = m.direct(p)
        for i in range(n):
            m.send(c, (ME, p)[i % 2], m.local(2026, 5, 1 + i // 2, 10, i, 5), "see you at the pier")


def one_day(m, ana, ben):
    c, g = m.direct(ana), m.group("Lake House", [ana, ben])
    for i in range(20):
        m.send(c, (ME, ana)[i % 2], m.local(2026, 6, 15, 8, i), "busy morning")
        m.send(g, (ME, ben)[i % 2], m.local(2026, 6, 15, 9, i), "busy morning")


def only_photos(m, ana, ben):
    c, g = m.direct(ana), m.group("Lake House", [ana, ben])
    for i in range(12):
        m.send(c, (ME, ana)[i % 2], m.local(2026, 5, 1 + i, 10), OBJ, 0, attachments=1)
        m.send(g, (ME, ben)[i % 2], m.local(2026, 5, 1 + i, 11), None, 0, how="none", attachments=1)


def never_wrote(m, ana, ben):
    """You only read: one saved friend writes, and a group is active."""
    c, g = m.direct(ben, "one_sided"), m.group("Lake House", [ana, ben])
    for i in range(12):
        m.send(c, ben, m.local(2026, 5, 1 + i, 10), "are you there")
        m.send(g, (ana, ben)[i % 2], m.local(2026, 5, 1 + i, 11), "anyone awake")


def no_letters(m, ana, ben):
    """Emoji and languages without spaces between words."""
    c = m.direct(ana)
    lines = [("🎉", 0, ("🎉",)), ("駅で会おう", 1, ()), ("😂", 0, ("😂",)), ("שלום", 1, ()), ("🎉", 0, ("🎉",)), ("...", 0, ())]
    for i in range(36):
        text, words, emoji = lines[i // 2 % 6]
        m.send(c, (ME, ana)[i % 2], m.local(2026, 5, 1 + i // 3, 10, i), text, words, emoji)


WORLDS = [one_group_message, two_messages, only_groups, only_direct, one_day, only_photos, never_wrote, no_letters]


def _register(build, year):
    def run(folder):
        m, ana, ben = world()
        build(m, ana, ben)
        return run_main(folder, mac=m, year=year)
    run.__name__ = "tiny_%s_%s" % (build.__name__, year or "all")
    named_run(run)
    return pytest.param(run.__name__, marks=pytest.mark.runs(run.__name__), id=run.__name__[5:])


CASES = [_register(w, None) for w in WORLDS] + [_register(w, 2026) for w in WORLDS]


@pytest.mark.parametrize("name", CASES)
def test_small_history(ran, name):
    run = ran[name].ok()
    want, stats = run.expected, run.stats
    assert run.report.exists() and len(run.html) > 2000
    if "never_wrote" in name:
        # A one-sided chat does not count next to a group that does
        assert (stats["group"]["total"], stats["direct"]["total"], stats["total_sent"]) == (12, 0, 0)
    assert (stats["total_messages"], stats["total_sent"], stats["total_received"]) == (want["total"], want["sent"], want["received"])
    assert stats["direct"]["people"] == want["direct"]["people"] and stats["group"]["chats"] == want["group"]["chats"]
    assert stats["words_sent"] == want["words_sent"]
    assert stats["active_days"] == want["active_days"] and stats["days_in_range"] == want["days_in_range"]
    check_invariants(stats)
    page = run.html
    for junk in (">nan<", ">None<", "Infinity", ">NaT<", "nan%"):
        assert junk not in page, junk


@named_run
def tiny_one_received(folder):
    m, ana, _ = world()
    m.send(m.direct(ana, "one_sided"), ana, m.local(2026, 6, 1, 10), "hello there")
    return run_main(folder, mac=m)


@pytest.mark.runs("tiny_one_received")
def test_a_single_unanswered_message(ran):
    """When nothing else counts, one-sided chats with saved people do."""
    run = ran["tiny_one_received"].ok()
    assert "one-sided" in run.said
    assert (run.stats["total_messages"], run.stats["total_received"]) == (1, 1)
    assert set(run.messages["contact_name"]) == {"Ana Castellan"}


@named_run
def tiny_only_noise(folder):
    m = FakeMac()
    code = m.direct(m.stranger("+13125550160"), "unnamed")
    for i in range(5):
        m.send(code, code.person, m.local(2026, 6, 1 + i, 10), "your code is ready")
    return run_main(folder, mac=m)


@pytest.mark.runs("tiny_only_noise")
def test_nothing_that_counts(ran):
    run = ran["tiny_only_noise"]
    assert "Traceback" not in run.said
    assert run.code != 0 and len(run.said.strip()) > 20
