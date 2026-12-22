"""When something is wrong the program says what, and what to do about it. Never a traceback."""
import os
import re
import sqlite3

import pytest

from conftest import run_main
from fakemac import ME, FakeMac, create_schema


def small():
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101")
    c = m.direct(ana)
    for year in (2024, 2025):
        for i in range(8):
            m.send(c, (ME, ana)[i % 2], m.local(year, 4, 1 + i), "plain words here")
    return m


def explained(run, *words):
    """Failed politely: a non-zero exit, no traceback, a short message with these words in it."""
    assert run.code != 0, run.said[-2000:]
    assert "Traceback" not in run.said and "Error:" not in run.said.replace("error:", ""), run.said[-2000:]
    said = run.said.strip()
    assert said, "it stopped without a word"
    for w in words:
        assert re.search(w, said, re.I), "%r is not in: %s" % (w, said[-1500:])
    assert len(run.err.strip().splitlines()) <= 6, run.err
    return said


@pytest.mark.background
def test_no_messages_database(tmp_path):
    explained(run_main(tmp_path), r"chat\.db|Messages", r"open|sign in|--db")


@pytest.mark.background
def test_db_option_with_a_wrong_path(tmp_path):
    explained(run_main(tmp_path, "--db", str(tmp_path / "nowhere/chat.db"), mac=small()), "nowhere")


@pytest.mark.skipif(os.getuid() == 0, reason="root can read everything")
@pytest.mark.parametrize("what", ["file", "folder"])
@pytest.mark.background
def test_no_permission(tmp_path, what):
    paths = small().write(tmp_path / "home")
    locked = paths["db"] if what == "file" else paths["db"].parent
    locked.chmod(0)
    try:
        explained(run_main(tmp_path, home=tmp_path / "home"), "Full Disk Access", "System Settings|Privacy")
    finally:
        locked.chmod(0o755)


@pytest.mark.parametrize("args", [(), ("--year", "2025"), ("--check",)])
@pytest.mark.background
def test_full_disk_access_is_off(tmp_path, args):
    """What macOS itself does: the file is there, opening it is 'not permitted'."""
    explained(run_main(tmp_path, *args, mac=small(), env={"FAKEMAC_NO_ACCESS": "1"}), "Full Disk Access")


@pytest.mark.parametrize("content", ["nothing", "no rows", "text", "another database", "a folder"])
@pytest.mark.background
def test_not_a_messages_database(tmp_path, content):
    db = tmp_path / "home/Library/Messages/chat.db"
    db.parent.mkdir(parents=True)
    if content == "nothing":
        db.write_bytes(b"")
    elif content == "text":
        db.write_text("this is not a database\n" * 200)
    elif content == "a folder":
        db.mkdir()
    else:
        conn = sqlite3.connect(db)
        if content == "no rows":
            create_schema(conn)
        else:
            conn.execute("CREATE TABLE recipes (id INTEGER)")
        conn.commit()
        conn.close()
    explained(run_main(tmp_path, home=tmp_path / "home"), r"empty|not a|no messages|cannot be read|Messages")


@pytest.mark.background
def test_a_year_without_messages_lists_the_years_that_have_some(tmp_path):
    explained(run_main(tmp_path, mac=small(), year=2019), "2019", "2024", "2025")


@pytest.mark.parametrize("value", ["abc", "20", "99999"])
@pytest.mark.background
def test_odd_years(tmp_path, value):
    run = run_main(tmp_path, "--year", value, mac=small())
    assert run.code != 0 and "Traceback" not in run.said and run.said.strip()


@pytest.mark.background
def test_unknown_option(tmp_path):
    run = run_main(tmp_path, "--everything", mac=small())
    assert run.code == 2 and "usage" in run.said.lower()


@pytest.mark.parametrize("package", ["pandas", "numpy", "plotly", "sklearn", "emoji", "pyarrow"])
@pytest.mark.background
def test_missing_package(tmp_path, package):
    explained(run_main(tmp_path, mac=small(), env={"FAKEMAC_MISSING": package}), "install", r"\./wrapped|requirements\.txt|pip")


@pytest.mark.background
def test_without_nltk_only_the_mood_is_missing(tmp_path):
    run = run_main(tmp_path, mac=small(), env={"FAKEMAC_MISSING": "nltk"})
    if run.code:
        explained(run, "install", "nltk")
    else:
        assert run.ok().stats["total_messages"] == 16


@pytest.mark.background
def test_not_a_mac(tmp_path):
    explained(run_main(tmp_path, env={"FAKEMAC_PLATFORM": "linux"}, drop_env=["WRAPPED_DB", "WRAPPED_ADDRESSBOOK"]), "mac")


@pytest.mark.skipif(os.getuid() == 0, reason="root can write everywhere")
@pytest.mark.background
def test_output_folder_that_cannot_be_written(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        explained(run_main(tmp_path, mac=small(), env={"WRAPPED_OUTPUT_DIR": str(locked / "out")}, drop_env=["WRAPPED_DUMP_INPUTS"]),
                  "locked|output")
    finally:
        locked.chmod(0o755)


@pytest.mark.background
def test_a_bad_overrides_file_is_ignored_with_a_note(tmp_path):
    small().write(tmp_path / "home")
    (tmp_path / "home/contacts_overrides.json").write_text("{not json")
    run = run_main(tmp_path, home=tmp_path / "home").ok()
    assert "overrides" in run.said


@pytest.mark.background
def test_wrong_now_is_explained(tmp_path):
    explained(run_main(tmp_path, mac=small(), env={"WRAPPED_NOW": "tomorrow-ish"}), "WRAPPED_NOW")


@pytest.mark.background
def test_a_damaged_address_book_only_costs_the_names(tmp_path):
    paths = small().write(tmp_path / "home")
    (paths["address_book"] / "AddressBook-v22.abcddb").write_text("garbage" * 500)
    run = run_main(tmp_path, home=tmp_path / "home").ok()
    assert run.stats["total_messages"] == 16
