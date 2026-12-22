"""The generator itself: same seed, same history; nobody real in it; and it contains the traps."""
import re
import sqlite3
import subprocess
import sys
from collections import Counter

import fakemac
from conftest import ROOT, TESTS


def dump(path):
    conn = sqlite3.connect(path)
    try:
        return "\n".join(conn.iterdump())
    finally:
        conn.close()


def test_same_seed_same_history(tmp_path, demo):
    a, b = demo.write(tmp_path / "a"), fakemac.demo().write(tmp_path / "b")
    assert dump(a["db"]) == dump(b["db"])
    assert dump(a["address_book"] / "AddressBook-v22.abcddb") == dump(b["address_book"] / "AddressBook-v22.abcddb")
    assert fakemac.demo().expected(2026) == demo.expected(2026)


def test_it_never_uses_the_product():
    source = (TESTS / "fakemac.py").read_text(encoding="utf-8")
    imported = set(re.findall(r"^\s*(?:from|import)\s+([\w.]+)", source, re.M))
    allowed = {"__future__", "argparse", "json", "plistlib", "random", "re", "sqlite3", "statistics", "sys", "uuid", "collections",
               "dataclasses", "datetime", "pathlib", "typing", "zoneinfo"}
    assert imported <= allowed, imported - allowed


def test_only_fictional_numbers_and_addresses(demo):
    handles = [h for h, _ in demo._handles] + [p for c in demo.cards for p in c["phones"] + c["emails"]]
    for h in handles:
        if "@" in h:
            assert re.fullmatch(r"[\w.]+@example\.(com|org|net)", h, re.I), h
            continue
        digits = re.sub(r"\D", "", h).lstrip("0")
        if h.startswith("urn:") or h.isalpha() or len(digits) <= 6:
            continue
        assert re.fullmatch(r"1?\d{3}55501\d\d|(44)?0?7700900\d{3}", digits), h


def test_the_database_looks_like_the_real_one(tmp_path, demo):
    conn = sqlite3.connect(demo.write(tmp_path)["db"])
    q = lambda sql: conn.execute(sql).fetchone()[0]
    assert q("SELECT COUNT(*) FROM message") == len(demo.rows)
    assert q("SELECT COUNT(*) FROM message WHERE text IS NULL AND attributedBody IS NOT NULL") > len(demo.rows) / 2
    assert q("SELECT COUNT(DISTINCT style) FROM chat") == 2                         # and some have none
    assert q("SELECT COUNT(*) FROM chat WHERE style IS NULL") == 2
    assert {r[0] for r in conn.execute("SELECT DISTINCT service FROM message")} == {"iMessage", "SMS", "RCS", None}
    kinds = {r[0] for r in conn.execute("SELECT DISTINCT associated_message_type FROM message")}
    assert set(range(2000, 2008)) | set(range(3000, 3008)) | {2, 3, 1000} <= kinds
    assert {r[0] for r in conn.execute("SELECT DISTINCT item_type FROM message")} == {0, 1, 2, 3, 4, 5, 6}
    conn.close()


def test_leaving_out_groups_would_give_other_answers(demo):
    """The demo is only useful if a tool that forgets the groups (or counts them where it must not)
    gets caught. Each of these answers differs between direct chats and everything."""
    for year in (None, 2025, 2026):
        rows = demo.counted(year)
        direct = [r for r in rows if r.convo.kind == "direct"]
        top = lambda rs, f: Counter(f(r) for r in rs).most_common(1)[0][0]
        assert top(rows, lambda r: r.local.hour) != top(direct, lambda r: r.local.hour)
        emoji = lambda rs: Counter(e for r in rs if r.from_me for e in r.emojis).most_common(1)[0][0]
        assert emoji(rows) != emoji(direct)
        assert sum(r.words for r in rows if r.from_me) != sum(r.words for r in direct if r.from_me)
        assert len({r.local.date() for r in rows}) != len({r.local.date() for r in direct})
    day = lambda rs: Counter(r.local.date() for r in rs).most_common(1)[0][0]
    rows = demo.counted(2025)
    assert day(rows) != day([r for r in rows if r.convo.kind == "direct"])
    assert demo.expected(2025)["busiest_day"][0]["top_kind"] == "group"
    assert demo.expected(2026)["busiest_day"][0]["top_kind"] == "person"


def test_command_line_writes_a_demo(tmp_path):
    p = subprocess.run([sys.executable, str(TESTS / "fakemac.py"), str(tmp_path / "mac"), "--timezone", "Europe/Paris"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "mac/Library/Messages/chat.db").exists()
    assert (tmp_path / "mac/expected.json").exists()
    # macOS has no `python` command, and the reader may be in any folder
    assert re.search(r"'/[^']*python[\d.]*' '%s'" % re.escape(str(ROOT / "main.py")), p.stdout)
    assert "WRAPPED_DB=" in p.stdout and "WRAPPED_TIMEZONE='Europe/Paris'" in p.stdout
