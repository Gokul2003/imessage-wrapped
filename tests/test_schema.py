"""Databases from other versions of macOS, and copies of a live database."""
import shutil
import sqlite3

import pytest

import config
import extract
from conftest import named_run, run_main
from fakemac import ME, FakeMac, demo

# Columns the product may use but cannot count on. (attributedBody is as old as Messages itself.)
OPTIONAL_MESSAGE = ["associated_message_type", "associated_message_guid", "item_type", "cache_has_attachments", "service", "account",
                    "destination_caller_id", "schedule_type", "schedule_state", "date_edited", "date_retracted", "is_sent",
                    "group_action_type", "balloon_bundle_id", "date_read", "date_delivered", "error", "attributedBody"]
OPTIONAL_CHAT = ["group_id", "display_name", "service_name", "room_name", "style"]


def small_world(**kw):
    m = FakeMac(**kw)
    ana, ben = m.saved("Ana", "Castellan", "+12025550101"), m.saved("Ben", "Okoro", "+12025550102")
    c, g = m.direct(ana), m.group("Lake House", [ana, ben])
    for i in range(10):
        m.send(c, (ME, ana)[i % 2], m.local(2026, 4, 1 + i), "plain words here", how="both")
        m.send(g, (ME, ana, ben)[i % 3], m.local(2026, 4, 1 + i, 15), "plain words here", how="both")
    return m


@pytest.mark.parametrize("table,column", [("message", c) for c in OPTIONAL_MESSAGE] + [("chat", c) for c in OPTIONAL_CHAT])
def test_each_optional_column_can_be_missing(tmp_path, monkeypatch, capsys, table, column):
    m = small_world(**{"drop_" + table: [column]})
    monkeypatch.setattr(config, "CHAT_DB_PATH", m.write_chat_db(tmp_path / "chat.db"))
    extract.get_own_handles_from_db()
    df = extract.extract_messages()
    assert len(df) == 20
    assert int(df["is_group"].sum()) == 10, "without chat.style, more than one participant makes a group"


@named_run
def macos_older(folder):
    return run_main(folder, mac=demo(macos="older"))


@named_run
def macos_ancient(folder):
    return run_main(folder, mac=demo(macos="ancient"))


@pytest.mark.parametrize("name", [pytest.param(n, marks=pytest.mark.runs(n)) for n in ("macos_older", "macos_ancient")])
def test_whole_run_on_an_older_mac(ran, name):
    """The full demo history in the layout of an older macOS. 'ancient' also has every date in seconds."""
    run = ran[name].ok()
    want, stats = run.expected, run.stats
    assert (stats["total_messages"], stats["total_sent"]) == (want["total"], want["sent"])
    assert stats["direct"] == {k: want["direct"][k] for k in ("total", "sent", "received", "people")}
    assert {k: stats["group"][k] for k in ("total", "sent", "received", "chats")} == {
        k: want["group"][k] for k in ("total", "sent", "received", "chats")}
    assert stats["words_sent"] == want["words_sent"]
    assert (stats["first_date"], stats["last_date"]) == (want["first_date"], want["last_date"])


def test_newest_messages_in_the_wal_file_are_read(tmp_path, monkeypatch, capsys):
    """While Messages is open its newest rows are in chat.db-wal, not yet in chat.db."""
    m = small_world()
    live = m.write_chat_db(tmp_path / "live/chat.db", wal=True)                     # still open
    copy = tmp_path / "copy"
    copy.mkdir()
    for suffix in ("", "-wal", "-shm"):
        shutil.copy(str(tmp_path / "live/chat.db") + suffix, copy)
    live.close()
    only_main = sqlite3.connect("file:%s?mode=ro&immutable=1" % (copy / "chat.db"), uri=True)
    assert only_main.execute("SELECT COUNT(*) FROM message").fetchone()[0] == 0     # the rows really are in the -wal file
    only_main.close()
    monkeypatch.setattr(config, "CHAT_DB_PATH", copy / "chat.db")
    assert len(extract.extract_messages()) == 20


def test_a_copy_without_its_wal_file_can_be_read(tmp_path, monkeypatch, capsys):
    """People copy just chat.db to another folder; the file still says it is in WAL mode."""
    m = small_world()
    m.write_chat_db(tmp_path / "live/chat.db", wal=True).close()                     # closing folds the rows in
    copy = tmp_path / "copy"
    copy.mkdir()
    shutil.copy(tmp_path / "live/chat.db", copy / "chat.db")
    copy.joinpath("chat.db").chmod(0o444)
    copy.chmod(0o555)
    try:
        monkeypatch.setattr(config, "CHAT_DB_PATH", copy / "chat.db")
        assert len(extract.extract_messages()) == 20
    finally:
        copy.chmod(0o755)


def test_entity_numbers_of_the_address_book_do_not_matter(tmp_path, monkeypatch, capsys):
    """Core Data numbers its record types differently from one macOS to the next."""
    import contacts
    for number in (19, 22, 24):
        m = small_world(contact_ent=number)
        folder = m.write_address_book(tmp_path / str(number))
        monkeypatch.setattr(config, "ADDRESSBOOK_PATH", folder)
        assert "Ana Castellan" in set(contacts.load_contacts().names.values())


@pytest.mark.parametrize("damage", ["date", "handle", "text"])
def test_damaged_rows_do_not_stop_the_run(tmp_path, monkeypatch, capsys, damage):
    m = small_world()
    path = m.write_chat_db(tmp_path / "chat.db")
    conn = sqlite3.connect(path)
    conn.execute({"date": "UPDATE message SET date = NULL WHERE ROWID = 3",
                  "handle": "UPDATE message SET handle_id = 999 WHERE ROWID = 3",
                  "text": "UPDATE message SET text = CAST(X'FF41FE' AS TEXT) WHERE ROWID = 3"}[damage])
    conn.commit()
    conn.close()
    monkeypatch.setattr(config, "CHAT_DB_PATH", path)
    df = extract.extract_messages()
    assert len(df) == (19 if damage == "date" else 20)
