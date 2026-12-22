"""The rules one by one, each on a history of a few rows: what counts, and whose it is.

These read and name the messages in this process (main.load_messages), without making a report.
"""
from collections import Counter
from datetime import timedelta

import pytest

import config
import contacts
import extract
import main
from fakemac import EDITED, ME, UNSENT, FakeMac, Person


class Loaded:
    def __init__(self, df, dropped, said):
        self.df, self.dropped, self.said = df, dropped, said
        self.direct = Counter(df.loc[~df["is_group"], "contact_name"])
        self.groups = Counter(df.loc[df["is_group"], "group_name"])
        self.chats = df.loc[df["is_group"], "chat_key"].nunique()
        self.reasons = dict(Counter(dropped["reason"]))


@pytest.fixture
def load(tmp_path, monkeypatch, capsys):
    def load(m, before=None, overrides=None):
        paths = m.write(tmp_path / "home")
        if before:
            import sqlite3
            conn = sqlite3.connect(paths["db"])
            before(conn)
            conn.commit()
            conn.close()
        monkeypatch.setenv("WRAPPED_NOW", m.now.isoformat())
        monkeypatch.setattr(config, "CHAT_DB_PATH", paths["db"])
        monkeypatch.setattr(config, "ADDRESSBOOK_PATH", paths["address_book"])
        monkeypatch.setattr(contacts, "load_contact_overrides", lambda: overrides or {})
        capsys.readouterr()
        found = Loaded(*main.load_messages(), capsys.readouterr().out)
        assert len(found.df) + len(found.dropped) == len(m.rows), "a row is lost or explained twice"
        return found
    return load


def world(**kw):
    m = FakeMac(**kw)
    return m, m.saved("Ana", "Castellan", "+12025550101"), m.saved("Ben", "Okoro", "+12025550102")


def chat(m, convo, n=10, month=3, voices=None, **kw):
    """n messages, one a day, the two sides taking turns."""
    voices = voices or (ME, convo.person or convo.members[0])
    return [m.send(convo, voices[i % len(voices)], m.local(2026, month, 1 + i % 28, 9 + i // 28, i % 60), "plain words here", **kw)
            for i in range(n)]


# -- sent again over another service ------------------------------------------------------------------

@pytest.mark.parametrize("first,second,gap,counted", [
    ("iMessage", "SMS", 119, 1), ("iMessage", "SMS", 300, 1), ("iMessage", "SMS", 3599, 1), ("iMessage", "SMS", 3600, 2),
    ("iMessage", "RCS", 600, 1), ("RCS", "SMS", 600, 1), ("iMessage", "iMessage", 5, 2),
    ("SMS", "iMessage", 119, 1), ("SMS", "iMessage", 121, 2), ("RCS", "iMessage", 121, 2), ("SMS", "RCS", 121, 2),
    ("SMS", None, 5, 2), (None, "SMS", 5, 2)])
@pytest.mark.parametrize("sender", ["me", "them"])
def test_the_same_words_on_another_service(load, first, second, gap, counted, sender):
    m, ana, _ = world()
    c = m.direct(ana)
    chat(m, c)
    who, at = ME if sender == "me" else ana, m.local(2026, 5, 1)
    m.send(c, who, at, "is this on", service=first or "SMS")
    m.send(c, who, at + timedelta(seconds=gap), "is this on", service=second or "SMS")
    for row, service in zip(m._messages[-2:], (first, second)):
        row["service"] = service
        if service is None:                        # the service is also known from the handle
            row["handle_id"] = 0
    found = load(m)
    assert found.direct["Ana Castellan"] == 10 + counted
    assert found.reasons.get("duplicate", 0) == 2 - counted


def test_each_repeat_is_compared_with_the_last_message_that_counts(load):
    """'ok' as iMessage, its SMS copy, and later a new 'ok': two messages. Three copies of one: one."""
    m, ana, _ = world()
    c = m.direct(ana)
    chat(m, c)
    for month, services in ((4, ("iMessage", "SMS", "iMessage")), (5, ("iMessage", "RCS", "SMS"))):
        for service, gap in zip(services, (0, 4, 60)):
            m.send(c, ME, m.local(2026, month, 28) + timedelta(seconds=gap), "ok then", service=service)
    found = load(m)
    assert found.direct["Ana Castellan"] == 10 + 2 + 1


def test_sent_again_to_the_other_address(load):
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101", more_handles=["ana@example.com"])
    c = m.direct(ana)
    for i in range(20):
        at = m.local(2026, 4, 1 + i)
        m.send(c, (ME, ana)[i % 2], at, "are you near", via="ana@example.com")
        if i < 5:
            m.send(c, (ME, ana)[i % 2], at + timedelta(seconds=5), "are you near", service="SMS")
    found = load(m)
    assert found.direct == {"Ana Castellan": 20} and found.reasons == {"duplicate": 5}


# -- rows without words -------------------------------------------------------------------------------

def test_unsent_failed_and_lost_messages(load):
    m, ana, _ = world()
    c = m.direct(ana)
    chat(m, c)
    at = [m.local(2026, 5, 1 + i) for i in range(12)]
    m.send(c, ana, at[0], None, 0, how="none", message_summary_info=UNSENT)
    m.send(c, ME, at[1], None, 0, how="none", message_summary_info=UNSENT, is_sent=1)
    m.send(c, ME, at[2], None, 0, how="none", date_edited=5, is_sent=1)
    m.send(c, ME, at[3], None, 0, how="none", date_retracted=5, is_sent=1)
    m.send(c, ana, at[4], None, 0, how="none")
    m.send(c, ME, at[5], None, 0, how="none", is_sent=0)
    m.send(c, ME, at[6], None, 0, how="none", message_summary_info=b"damaged", is_sent=1)          # counts
    m.send(c, ME, at[7], None, 0, how="none", message_summary_info=EDITED, is_sent=1)              # counts
    m.send(c, ME, at[8], "never left", error=22, is_sent=0)
    m.send(c, ME, at[9], "left in the end", error=22, is_sent=1)                                   # counts
    m.send(c, ME, at[10], "no error yet", error=0, is_sent=0)                                      # counts
    m.send(c, ana, at[11], "from her", error=35, is_sent=0)                                        # counts
    found = load(m)
    assert found.reasons == {"unsent": 4, "empty": 2, "not_sent": 1}
    assert found.direct["Ana Castellan"] == 10 + 5
    assert not found.df["is_attachment_only"].any()


def test_a_database_that_does_not_say_what_was_sent(load):
    """Without is_sent nothing is known to have failed, and an empty row is just empty."""
    m, ana, _ = world(drop_message=["is_sent"])
    c = m.direct(ana)
    chat(m, c)
    m.send(c, ME, m.local(2026, 5, 1), "with an error", error=22)
    m.send(c, ME, m.local(2026, 5, 2), None, 0, how="none")
    found = load(m)
    assert found.direct["Ana Castellan"] == 11 and found.reasons == {"empty": 1}


# -- one message, several chats -------------------------------------------------------------------------

def test_a_message_in_two_chats_belongs_to_the_person_it_names(load):
    m, ana, ben = world()
    a, b = m.direct(ana), m.direct(ben)
    chat(m, a), chat(m, b)
    row = m.send(b, ben, m.local(2026, 5, 1), "for one of you")
    m._cmj.insert(0, (a.chats[ana.handles[0], "iMessage"], row.id, 0))
    found = load(m)
    assert found.direct == {"Ana Castellan": 10, "Ben Okoro": 11} and not found.reasons


def test_a_deleted_chat_does_not_take_its_messages_along(load):
    m, ana, _ = world()
    chat(m, m.direct(ana), 20)
    gone, both = 6, 5
    found = load(m, before=lambda conn: conn.executescript(
        "INSERT INTO chat_message_join (chat_id, message_id) VALUES (0, %d), (999, %d);"
        "UPDATE message SET handle_id = 0 WHERE ROWID = %d;"                 # as for many sent messages
        "UPDATE chat_message_join SET chat_id = 999 WHERE message_id = %d" % (both, both, both, gone)))
    assert found.direct["Ana Castellan"] == 19 and found.reasons == {"no_chat": 1}


# -- which numbers are your own ---------------------------------------------------------------------------

@pytest.mark.parametrize("size,named", [(100, 1), (180, 2), (100, 6)])
def test_a_friend_named_as_the_receiving_number_stays_a_friend(load, size, named):
    m, ana, ben = world(me_card=False)
    rows = chat(m, m.direct(ben), 60)
    chat(m, m.direct(ana), size - 60)
    for r in rows[:named]:
        m._messages[r.id - 1]["destination_caller_id"] = ben.handles[0]
    found = load(m)
    assert found.direct["Ben Okoro"] == 60 and not found.reasons


def test_texting_yourself_is_still_recognized_without_a_card(load):
    m, ana, _ = world(me_card=False)
    chat(m, m.direct(ana), 30)
    me = m.direct(Person("me", [m.me_phone], False), "self_chat")
    chat(m, me, 40)
    found = load(m)
    assert found.direct == {"Ana Castellan": 30} and found.reasons == {"self_chat": 40}


def test_a_foreign_number_that_ends_like_yours_is_not_yours(load):
    m = FakeMac(me_phone="+17700900140")
    cy = m.saved("Cy", "Lindqvist", "+447700900140")
    chat(m, m.direct(cy), 30)
    assert load(m).direct == {"Cy Lindqvist": 30}


@pytest.mark.parametrize("source", [0, 1])
def test_a_number_you_share_with_somebody(load, source):
    """Your parents' phone, on your card and on theirs."""
    m, ana, _ = world()
    m.cards[0]["phones"].append("202-555-0177")
    dad = m.saved("Dad", None, "+12025550177", source=source)
    m.cards.insert(source, m.cards.pop())                       # before and after your own card
    chat(m, m.direct(ana)), chat(m, m.direct(dad), 40)
    found = load(m)
    assert found.direct == {"Ana Castellan": 10, "Dad": 40} and not found.reasons


# -- who is who -------------------------------------------------------------------------------------------

def test_one_unsaved_number_in_two_spellings(load):
    m, ana, _ = world()
    m.direct(ana)
    pal = Person("Unsaved ·0142", ["+447700900142", "07700900142"], False)
    c = m.direct(pal)
    for i in range(30):
        m.send(c, (ME, pal)[i % 2], m.local(2026, 4, 1 + i % 28, 9 + i // 28), "about the piano", via=pal.handles[i % 3 == 2])
    found = load(m)
    assert found.direct == {"Unsaved ·0142": 30}


def test_an_ambiguous_spelling_stays_apart(load):
    """07700 900142 could be either of these two, so it is counted on its own."""
    m = FakeMac()
    handles = ["+44" + "7700900142", "+33" + "7700900142", "07700900142"]
    for i, h in enumerate(handles):
        chat(m, m.direct(m.stranger(h)), 10 + 2 * i, month=3 + i)
    assert sorted(load(m).direct.values()) == [10, 12, 14]


def test_a_saved_short_code_is_a_person(load):
    m = FakeMac()
    for p in (m.saved("Office", "Line", "48210"), Person("code", ["48211"], False)):
        chat(m, m.direct(p), 8)
    found = load(m)
    assert found.direct == {"Office Line": 8} and found.reasons == {"unnamed_contact": 8}


def test_father_and_son(load):
    """The suffix on the card is part of the name."""
    m = FakeMac()
    m.card("John", "Example", ["+12025550131"])
    m.card("John", "Example", ["+13125550131"], suffix="Jr.")
    for i, h in enumerate(("+12025550131", "+13125550131")):
        chat(m, m.direct(Person("", [h])), 10 + 4 * i)
    assert load(m).direct == {"John Example": 10, "John Example Jr.": 14}


def test_two_cards_with_one_name_are_always_mentioned(load):
    """Even when one conversation ended before the other began. The same card in two accounts is not."""
    m, ana, _ = world()
    m.card("Ana", "Castellan", ["(202) 555-0101", "+1 202 555 0109"], source=1)
    c = m.direct(ana)
    chat(m, c), chat(m, c, via="+12025550109", month=4)
    for month, h in ((2, "+12025550131"), (4, "+13125550131")):
        m.card("Mike", None, [h])
        chat(m, m.direct(Person("Mike", [h])), 2 * month + 10, month=month)
    found = load(m)
    assert found.direct == {"Ana Castellan": 20, "Mike": 32}
    assert "'Mike' combines 2 Contacts cards (18 + 14 messages)" in found.said
    assert "Ana Castellan" not in found.said
    renamed = load(m, overrides={"+13125550131": "Mike from work"})
    assert renamed.direct == {"Ana Castellan": 20, "Mike": 14, "Mike from work": 18} and "combines" not in renamed.said


# -- which chat rows are one group ------------------------------------------------------------------------

def test_the_group_name_is_the_one_used_last(load):
    m, ana, ben = world()
    g = m.group("New Name", [ana, ben], group_id="ONE")
    m.group_chat(g, service="SMS", group_id="ONE", name="Old Name")
    m.send(g, ana, m.local(2026, 2, 1), "from the old phone", via=1, service="SMS")
    m.send(g, ana, m.local(2026, 4, 1), "from the new phone")
    assert load(m).groups == {"New Name": 2}


def test_an_unnamed_sms_copy_joins_the_named_group(load):
    m, ana, ben = world()
    g = m.group("Lake House", [ana, ben])
    m.group_chat(g, service="SMS", name=None)
    for via, service in ((0, "iMessage"), (1, "SMS")):
        chat(m, g, 5, month=3 + via, via=via, service=service)
    found = load(m)
    assert found.groups == {"Lake House": 10} and found.chats == 1


@pytest.mark.parametrize("case", ["iMessage", "two names", "other people"])
def test_groups_that_stay_apart(load, case):
    """iMessage groups can be named, so an unnamed one is another group. With two named groups of the
    same people nobody knows which one the SMS copy belongs to."""
    m, ana, ben = world()
    cy = m.saved("Cy", "Lindqvist", "+12025550103")
    chat(m, m.group("Lake House", [ana, ben]), 5)
    if case == "two names":
        chat(m, m.group("Ski Trip", [ana, ben]), 5, month=4)
    chat(m, m.group(None, [ana, cy] if case == "other people" else [ana, ben], service="iMessage" if case == "iMessage" else "SMS"),
         5, month=5)
    assert load(m).chats == (3 if case == "two names" else 2)


def test_a_group_listed_by_number_and_by_email(load):
    """The people are the same, so with the same name, or both without one, it is one group."""
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101", more_handles=["ana@example.com"])
    ben, mail = m.saved("Ben", "Okoro", "+12025550102"), Person("Ana Castellan", ["ana@example.com"])
    for i, name in enumerate(("Lake House", None)):
        g = m.group(name, [ana, ben])
        m.group_chat(g, service="SMS", members=[mail, ben])
        for via, who in ((0, ana), (1, mail)):
            chat(m, g, 6, month=2 * i + via + 1, voices=(ME, who), via=via, service=("iMessage", "SMS")[via])
    found = load(m)
    assert found.groups == {"Lake House": 12, "Ana, Ben": 12} and found.chats == 2
    assert set(found.df["group_members"]) == {2}


# -- settings ---------------------------------------------------------------------------------------------

def test_excluded_people_and_groups_are_nowhere(load, monkeypatch):
    m, ana, ben = world()
    cy = m.saved("Cy", "Lindqvist", "+12025550103")
    chat(m, m.direct(ana), 20), chat(m, m.direct(ben), 12)
    chat(m, m.group("Book Club", [ana, ben]), 9)
    chat(m, m.group(None, [ana, ben, cy]), 15, voices=(ME, ana, ana, ben, cy))
    monkeypatch.setattr(contacts, "EXCLUDED_CONTACTS", {"ana castellan", "Book Club"})
    found = load(m)
    assert found.direct == {"Ben Okoro": 12} and found.groups == {"Ben, Cy + 1 more": 15}
    assert found.reasons == {"excluded_contact": 29}

    from analysis.report_inputs import build_report_inputs
    from report import generate_report
    kwargs = build_report_inputs(found.df, found.dropped)
    page = generate_report(**kwargs)
    everything = page + repr({k: v for k, v in kwargs.items() if k != "charts"}) + "".join(
        c.to_json() for c in kwargs["charts"].values() if hasattr(c, "to_json"))
    assert "Ben" in everything
    for name in ("Ana", "Castellan", "Book Club"):
        assert name not in everything


def test_min_year(load, monkeypatch):
    m, ana, _ = world()
    c = m.direct(ana)
    chat(m, c)
    for i in range(8):
        m.send(c, (ME, ana)[i % 2], m.local(2024 + i // 4, 12, 28 + i % 4, 23, 59), "from another time")
    monkeypatch.setattr(config, "MIN_YEAR", 2025)
    found = load(m)
    assert sorted(set(found.df["year"])) == [2025, 2026] and found.reasons == {"before_min_year": 4}


def test_reading_without_naming_removes_copies_too(tmp_path, monkeypatch, capsys):
    """extract_messages on its own, as other tools may use it."""
    m, ana, _ = world()
    c = m.direct(ana)
    m.send(c, ana, m.local(2026, 5, 1), "is this on")
    m.send(c, ana, m.local(2026, 5, 1, 12, 5), "is this on", service="SMS")
    monkeypatch.setattr(config, "CHAT_DB_PATH", m.write_chat_db(tmp_path / "chat.db"))
    monkeypatch.setenv("WRAPPED_NOW", m.now.isoformat())
    assert len(extract.extract_messages()) == 1
