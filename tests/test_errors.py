"""When something is wrong the program says what, and what to do about it. Never a traceback."""
import os
import re
import sqlite3
import sys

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
    explained(run_main(tmp_path, home=tmp_path / "home"), {
        "nothing": "Open the Messages app", "no rows": "Open the Messages app", "text": "not a Messages database",
        "another database": "Open the Messages app", "a folder": "cannot be read"}[content])


@pytest.mark.background
def test_db_option_with_another_database(tmp_path):
    conn = sqlite3.connect(tmp_path / "recipes.db")
    conn.execute("CREATE TABLE recipes (id INTEGER)")
    conn.close()
    explained(run_main(tmp_path, "--db", str(tmp_path / "recipes.db"), mac=small()), "recipes.db is not a Messages database", "copy of chat.db")


@pytest.mark.background
def test_check_on_an_empty_database(tmp_path):
    db = tmp_path / "home/Library/Messages/chat.db"
    db.parent.mkdir(parents=True)
    db.write_bytes(b"")
    explained(run_main(tmp_path, "--check", home=tmp_path / "home"), "Open the Messages app")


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


@pytest.mark.parametrize("package", ["pandas", "numpy", "sklearn", "emoji", "pyarrow"])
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


@pytest.mark.skipif(os.getuid() == 0, reason="root can write everywhere")
@pytest.mark.parametrize("args", [(), ("--check",)])
@pytest.mark.background
def test_existing_output_folder_that_is_read_only(tmp_path, args):
    """The data folder in it can be written, the folder for the report cannot."""
    out = tmp_path / "out"
    (out / "data").mkdir(parents=True)
    out.chmod(0o555)
    try:
        explained(run_main(tmp_path, *args, mac=small(), env={"WRAPPED_OUTPUT_DIR": str(out)}, drop_env=["WRAPPED_DUMP_INPUTS"]),
                  re.escape(str(out)), "WRAPPED_OUTPUT_DIR")
    finally:
        out.chmod(0o755)


@pytest.mark.background
def test_a_disk_that_fills_up(tmp_path):
    """The system refuses to write more than 1,500 bytes to a file, too little for the statistics."""
    out = tmp_path / "output"
    (out / "data").mkdir(parents=True)
    (out / "wrapped.html").write_text("the last report")
    limit = "import resource, runpy, signal, sys; resource.setrlimit(resource.RLIMIT_FSIZE, (1500, 1500)); " \
            "signal.signal(signal.SIGXFSZ, signal.SIG_IGN); sys.argv = sys.argv[2:]; " \
            "sys.path.insert(0, sys.argv[0].rpartition('/')[0]); runpy.run_path(sys.argv[0], run_name='__main__')"
    explained(run_main(tmp_path, mac=small(), prefix=[sys.executable, "-c", limit], drop_env=["WRAPPED_DUMP_INPUTS"]),
              "could not be saved", "too large", "WRAPPED_OUTPUT_DIR")
    assert (out / "wrapped.html").read_text() == "the last report"


def test_half_a_page_is_never_left_behind(tmp_path, monkeypatch, capsys):
    """The disk is full in the middle of the page itself: the last report survives."""
    import config
    import main
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    assert main._write_page("the last report", "wrapped.html").read_text() == "the last report"

    def full(path, text, **options):
        with open(path, "w") as f:
            f.write(text[:5])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(type(tmp_path), "write_text", full)
    with pytest.raises(OSError):
        main._write_page("the new report", "wrapped.html")
    assert [(f.name, f.read_text()) for f in tmp_path.iterdir()] == [("wrapped.html", "the last report")]


@pytest.mark.background
def test_the_output_is_private(tmp_path):
    """Other accounts on the same Mac cannot open the folder with the messages."""
    run = run_main(tmp_path, mac=small()).ok()
    assert [oct(p.stat().st_mode & 0o777) for p in (run.output, run.output / "data")] == ["0o700", "0o700"]


@pytest.mark.background
def test_a_terminal_without_unicode(tmp_path):
    run = run_main(tmp_path, home=small().write(tmp_path / "home", address_book=False)["home"], env={"PYTHONIOENCODING": "ascii"}).ok()
    assert "Unsaved ?1234" in run.out


@pytest.mark.background
def test_a_failed_download_is_quiet(tmp_path):
    """Without NLTK's word list and without network there is one note, not NLTK's own errors."""
    run = run_main(tmp_path, mac=small(), env={"NLTK_DATA": str(tmp_path / "none")}).ok()
    assert "nltk_data" not in run.said and "word list" in run.out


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
    assert "damaged" in run.said


@pytest.mark.parametrize("args", [(), ("--check",)])
@pytest.mark.background
def test_one_of_two_address_books_is_damaged(tmp_path, args):
    m = small()
    m.card("Ben", "Okoro", ["+12025550102"], source=1)
    book = m.write(tmp_path / "home")["address_book"]
    next(book.glob("Sources/*/*.abcddb")).write_text("garbage" * 500)
    run = run_main(tmp_path, *args, home=tmp_path / "home")
    assert run.code == 0 and "1 more address book could not be read" in run.out


@pytest.mark.background
def test_no_address_book_is_not_a_matter_of_permission(tmp_path):
    small().write(tmp_path / "home", address_book=False)
    run = run_main(tmp_path, home=tmp_path / "home").ok()
    assert "No contacts were found" in run.out and "Full Disk Access" not in run.said


@pytest.mark.skipif(os.getuid() == 0, reason="root can read everything")
@pytest.mark.background
def test_an_address_book_that_is_not_allowed(tmp_path):
    book = small().write(tmp_path / "home")["address_book"]
    book.chmod(0)
    try:
        assert "Full Disk Access" in run_main(tmp_path, home=tmp_path / "home").ok().out
    finally:
        book.chmod(0o755)


@pytest.mark.background
@pytest.mark.parametrize("first, warned", [((2025, 11, 24), True), ((2025, 1, 5), False), ((2024, 6, 1), False)])
def test_says_when_older_messages_seem_to_be_missing(tmp_path, first, warned):
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101")
    c = m.direct(ana)
    if first[0] == 2024:
        m.send(c, ana, m.local(*first), "hello from last year")
    for i in range(12):
        m.send(c, (ME, ana)[i % 2], m.local(2025, *((11, 24 + i // 2) if first[0] == 2024 else (first[1], first[2] + i // 2))), "plain words here")
    run = run_main(tmp_path, "--year", "2025", mac=m).ok()
    assert ("no messages from before November 24, 2025" in run.out) == warned
    page = (tmp_path / "output" / "story_2025.html")
    pages = [page] if page.exists() else list(tmp_path.rglob("story_2025.html"))
    assert len(pages) == 1
    assert ("From Nov 24 to" in pages[0].read_text(encoding="utf-8")) == warned
