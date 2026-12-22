"""Local time: calendar years, days and hours must be those of the clock on the wall.

The expected values are written out by hand from the published rules of each zone, so they do not
depend on any library's idea of the zone.
"""
import json
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from conftest import GUARD, REAL_HOME, ROOT, run_main
from fakemac import ME, FakeMac

# UTC instant -> local date and hour
WALL_CLOCK = {
    "America/New_York": [
        ("2026-01-01T04:59:59", "2025-12-31", 23), ("2026-01-01T05:00:00", "2026-01-01", 0),
        ("2026-03-08T06:59:59", "2026-03-08", 1), ("2026-03-08T07:00:00", "2026-03-08", 3),   # 2 o'clock does not exist
        ("2025-11-02T05:30:00", "2025-11-02", 1), ("2025-11-02T06:30:00", "2025-11-02", 1),   # 1 o'clock happens twice
        ("2025-11-02T07:00:00", "2025-11-02", 2)],
    "America/Los_Angeles": [("2026-01-01T07:59:59", "2025-12-31", 23), ("2026-01-01T08:00:00", "2026-01-01", 0)],
    "America/St_Johns": [("2026-01-01T03:29:59", "2025-12-31", 23), ("2026-01-01T03:30:00", "2026-01-01", 0)],
    "Europe/London": [
        ("2025-12-31T23:59:59", "2025-12-31", 23), ("2026-01-01T00:00:00", "2026-01-01", 0),
        ("2026-03-29T00:59:59", "2026-03-29", 0), ("2026-03-29T01:00:00", "2026-03-29", 2),
        ("2025-10-26T00:30:00", "2025-10-26", 1), ("2025-10-26T01:30:00", "2025-10-26", 1)],
    "Asia/Kolkata": [("2025-12-31T18:29:59", "2025-12-31", 23), ("2025-12-31T18:30:00", "2026-01-01", 0)],
    "Asia/Kathmandu": [("2025-12-31T18:14:59", "2025-12-31", 23), ("2025-12-31T18:15:00", "2026-01-01", 0)],
    "Pacific/Auckland": [
        ("2025-12-31T10:59:59", "2025-12-31", 23), ("2025-12-31T11:00:00", "2026-01-01", 0),
        ("2026-04-04T13:59:59", "2026-04-05", 2), ("2026-04-04T14:00:00", "2026-04-05", 2),
        ("2025-09-27T13:59:59", "2025-09-28", 1), ("2025-09-27T14:00:00", "2025-09-28", 3)],
    "Australia/Lord_Howe": [                                                                    # moves by half an hour
        ("2025-12-31T12:59:59", "2025-12-31", 23), ("2025-12-31T13:00:00", "2026-01-01", 0),
        ("2026-04-04T14:59:59", "2026-04-05", 1), ("2026-04-04T15:00:00", "2026-04-05", 1), ("2026-04-04T15:30:00", "2026-04-05", 2)],
    "Pacific/Kiritimati": [("2025-12-31T09:59:59", "2025-12-31", 23), ("2025-12-31T10:00:00", "2026-01-01", 0)],
    "UTC": [("2025-12-31T23:59:59", "2025-12-31", 23), ("2026-01-01T00:00:00", "2026-01-01", 0)],
}
# Instants spread over some years, for comparing with the machine's own clock
SPREAD = [datetime(2018 + i % 8, 1 + i % 12, 1 + i * 7 % 28, i * 5 % 24, 31, tzinfo=timezone.utc) for i in range(96)]

PROBE = """
import contextlib, io, json, sys
with contextlib.redirect_stdout(io.StringIO()):
    from extract import extract_messages
    df = extract_messages()
json.dump([[int(r.message_id), int(r.year), int(r.month), str(r.date)[:10], int(r.hour), int(r.day_of_week)] for r in df.itertuples()], sys.stdout)
"""


def probe(db, zone, folder, **env):
    e = {"PATH": "/usr/bin:/bin", "HOME": str(folder), "PYTHONPATH": "%s:%s" % (GUARD, ROOT), "PYTHONDONTWRITEBYTECODE": "1",
         "FAKEMAC_REAL_HOME": REAL_HOME, "WRAPPED_DB": str(db), "WRAPPED_ADDRESSBOOK": str(folder / "none"),
         "WRAPPED_OUTPUT_DIR": str(folder / "out"), "WRAPPED_NOW": "2026-06-15T12:00:00+00:00", **env}
    if zone:
        e["WRAPPED_TIMEZONE"] = zone
    p = subprocess.run([sys.executable, "-c", PROBE], cwd=str(folder), env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    assert p.returncode == 0, p.stderr[-2000:]
    return {row[0]: row[1:] for row in json.loads(p.stdout)}


@pytest.fixture(scope="module")
def clocks(tmp_path_factory):
    """One database with all the instants; {zone: [message id, ...]} and the ids of SPREAD."""
    m = FakeMac(tz="UTC")
    c = m.direct(m.saved("Ana", "Castellan", "+12025550101"))
    ids = {}
    for zone, rows in WALL_CLOCK.items():
        ids[zone] = [m.send(c, (ME, c.person)[i % 2], datetime.fromisoformat(t).replace(tzinfo=timezone.utc), "tick tock").id
                     for i, (t, _, _) in enumerate(rows)]
    ids[None] = [m.send(c, (ME, c.person)[i % 2], t, "tick tock").id for i, t in enumerate(SPREAD)]
    folder = tmp_path_factory.mktemp("clocks")
    return m.write_chat_db(folder / "chat.db"), ids, folder


@pytest.mark.parametrize("zone", WALL_CLOCK)
def test_wall_clock(clocks, zone):
    db, ids, folder = clocks
    got = probe(db, zone, folder)
    for i, (utc, day, hour) in zip(ids[zone], WALL_CLOCK[zone]):
        year, month, shown, h, weekday = got[i]
        assert (shown, h) == (day, hour), "%s UTC in %s" % (utc, zone)
        assert (year, month) == (int(day[:4]), int(day[5:7]))
        assert weekday == datetime.fromisoformat(day).weekday()


def test_without_a_setting_it_is_this_macs_own_time(clocks):
    """Compared with the C library's local time, including summer time in other years."""
    db, ids, folder = clocks
    got = probe(db, None, folder)
    for i, t in zip(ids[None], SPREAD):
        here = t.astimezone()                                              # the C library's idea of local time
        assert got[i][2:4] == [here.date().isoformat(), here.hour], t


@pytest.mark.runs("demo_all")
def test_new_year_in_the_report(ran):
    """The demo has messages in the last and first seconds of three years, in direct and group chats."""
    run = ran["demo_all"].ok()
    table = run.messages.set_index("message_id")
    rows = [r for r in run.mac.rows if r.tag == "new year"]
    assert len(rows) == 12
    for r in rows:
        assert table.loc[r.id, "year"] == r.local.year, r.local


@pytest.mark.background
def test_unknown_time_zone_is_explained(tmp_path):
    run = run_main(tmp_path, mac=FakeMac(), env={"WRAPPED_TIMEZONE": "Mars/Olympus"})
    assert run.code != 0 and "Traceback" not in run.said and "Mars/Olympus" in run.said


@pytest.mark.runs("demo_all")
def test_dates_in_seconds_and_nanoseconds_mix(ran):
    run = ran["demo_all"].ok()
    old = [r.id for r in run.mac.rows if r.tag == "date in seconds"]
    assert set(run.messages.set_index("message_id").loc[old, "year"]) == {2012}
