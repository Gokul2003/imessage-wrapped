#!/usr/bin/env python3
"""A fake Mac: an invented Messages history, an invented address book, and the right answers.

    python tests/fakemac.py DIR                     write the demo Mac into DIR
    python tests/fakemac.py DIR --timezone Asia/Tokyo --macos older

It writes DIR/Library/Messages/chat.db, DIR/Library/Application Support/AddressBook/... and
DIR/expected.json, then prints the command that runs the report on it.

Rules this file keeps:
- Everybody is invented. Phone numbers come from the ranges reserved for fiction
  (US/Canada 555-01xx, UK 07700 900xxx), emails from example.com/.org/.net.
- It never imports the product. Each row is written together with what should happen to it
  (its `fate`), so the expected answers are known by construction, not by re-running the code
  under test.
- Same seed, same history, byte for byte.

Only the standard library is used, and it runs on Python 3.9 and later.
"""
from __future__ import annotations

import argparse
import json
import plistlib
import random
import re
import sqlite3
import statistics
import sys
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

COCOA_EPOCH = 978307200          # 2001-01-01 00:00:00 UTC
OBJ = "\ufffc"                   # where an attachment sits inside a message
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
COUNTED = "counted"
# message_summary_info of an edited message and of an unsent one ('rp': the parts that were taken back)
EDITED = plistlib.dumps({"amc": 1, "ec": {"0": []}, "ust": True}, fmt=plistlib.FMT_BINARY)
UNSENT = plistlib.dumps({"amc": 1, "otr": {"0": {"le": 9, "lo": 0}}, "rp": [0], "ust": True}, fmt=plistlib.FMT_BINARY)


# --------------------------------------------------------------------------------------------
# attributedBody: Apple's "typedstream" archive of an NSAttributedString
# --------------------------------------------------------------------------------------------

def _ts_int(n: int) -> bytes:
    """An integer the way NSArchiver writes it: 1 byte, 0x81 + 2 bytes, or 0x82 + 4 bytes."""
    if n < 0x80:
        return bytes([n])
    if n < 0x8000:
        return b"\x81" + n.to_bytes(2, "little")
    return b"\x82" + n.to_bytes(4, "little")


def typedstream(text: str, mutable: bool = False) -> bytes:
    """Archive `text` exactly as NSArchiver does (test_decoder compares it with the real thing)."""
    raw = text.encode("utf-8")
    utf16 = len(text.encode("utf-16-le")) // 2
    head = b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84"
    if mutable:
        cls = (b"\x19NSMutableAttributedString\x00\x84\x84\x12NSAttributedString\x00\x84\x84\x08NSObject\x00"
               b"\x85\x92\x84\x84\x84\x0fNSMutableString\x01\x84\x84\x08NSString\x01\x95")
        ref, name, value = b"\x95", b"\x98\x98", b"\x9b\x9b"
    else:
        cls = (b"\x12NSAttributedString\x00\x84\x84\x08NSObject\x00\x85\x92\x84\x84\x84\x08NSString\x01\x94")
        ref, name, value = b"\x94", b"\x96\x96", b"\x99\x99"
    return (head + cls + b"\x84\x01+" + _ts_int(len(raw)) + raw
            + b"\x86\x84\x02iI\x01" + _ts_int(utf16)
            + b"\x92\x84\x84\x84\x0cNSDictionary\x00" + ref + b"\x84\x01i\x01\x92\x84" + name
            + b"\x1d__kIMMessagePartAttributeName\x86\x92\x84\x84\x84\x08NSNumber\x00\x84\x84\x07NSValue\x00"
            + ref + b"\x84\x01*\x84" + value + b"\x00\x86\x86\x86")


# --------------------------------------------------------------------------------------------
# Schema (structure of a real chat.db, no rows). Triggers are left out: they call functions that
# only exist inside Messages.
# --------------------------------------------------------------------------------------------

MESSAGE_COLUMNS = """
ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT UNIQUE NOT NULL, text TEXT, replace INTEGER DEFAULT 0,
service_center TEXT, handle_id INTEGER DEFAULT 0, subject TEXT, country TEXT, attributedBody BLOB,
version INTEGER DEFAULT 0, type INTEGER DEFAULT 0, service TEXT, account TEXT, account_guid TEXT,
error INTEGER DEFAULT 0, date INTEGER, date_read INTEGER, date_delivered INTEGER, is_delivered INTEGER DEFAULT 0,
is_finished INTEGER DEFAULT 0, is_emote INTEGER DEFAULT 0, is_from_me INTEGER DEFAULT 0, is_empty INTEGER DEFAULT 0,
is_delayed INTEGER DEFAULT 0, is_auto_reply INTEGER DEFAULT 0, is_prepared INTEGER DEFAULT 0,
is_read INTEGER DEFAULT 0, is_system_message INTEGER DEFAULT 0, is_sent INTEGER DEFAULT 0,
has_dd_results INTEGER DEFAULT 0, is_service_message INTEGER DEFAULT 0, is_forward INTEGER DEFAULT 0,
was_downgraded INTEGER DEFAULT 0, is_archive INTEGER DEFAULT 0, cache_has_attachments INTEGER DEFAULT 0,
cache_roomnames TEXT, was_data_detected INTEGER DEFAULT 0, was_deduplicated INTEGER DEFAULT 0,
is_audio_message INTEGER DEFAULT 0, is_played INTEGER DEFAULT 0, date_played INTEGER, item_type INTEGER DEFAULT 0,
other_handle INTEGER DEFAULT 0, group_title TEXT, group_action_type INTEGER DEFAULT 0,
share_status INTEGER DEFAULT 0, share_direction INTEGER DEFAULT 0, is_expirable INTEGER DEFAULT 0,
expire_state INTEGER DEFAULT 0, message_action_type INTEGER DEFAULT 0, message_source INTEGER DEFAULT 0,
associated_message_guid TEXT, associated_message_type INTEGER DEFAULT 0, balloon_bundle_id TEXT, payload_data BLOB,
expressive_send_style_id TEXT, associated_message_range_location INTEGER DEFAULT 0,
associated_message_range_length INTEGER DEFAULT 0, time_expressive_send_played INTEGER, message_summary_info BLOB,
ck_sync_state INTEGER DEFAULT 0, ck_record_id TEXT, ck_record_change_tag TEXT, destination_caller_id TEXT,
is_corrupt INTEGER DEFAULT 0, reply_to_guid TEXT, sort_id INTEGER, is_spam INTEGER DEFAULT 0,
has_unseen_mention INTEGER DEFAULT 0, thread_originator_guid TEXT, thread_originator_part TEXT,
syndication_ranges TEXT, synced_syndication_ranges TEXT, was_delivered_quietly INTEGER DEFAULT 0,
did_notify_recipient INTEGER DEFAULT 0, date_retracted INTEGER DEFAULT 0, date_edited INTEGER DEFAULT 0,
was_detonated INTEGER DEFAULT 0, part_count INTEGER, is_stewie INTEGER DEFAULT 0, is_kt_verified INTEGER DEFAULT 0,
is_sos INTEGER DEFAULT 0, is_critical INTEGER DEFAULT 0, bia_reference_id TEXT DEFAULT NULL,
fallback_hash TEXT DEFAULT NULL, associated_message_emoji TEXT DEFAULT NULL,
is_pending_satellite_send INTEGER DEFAULT 0, needs_relay INTEGER DEFAULT 0, schedule_type INTEGER DEFAULT 0,
schedule_state INTEGER DEFAULT 0, sent_or_received_off_grid INTEGER DEFAULT 0, date_recovered INTEGER DEFAULT 0,
is_time_sensitive INTEGER DEFAULT 0, ck_chat_id TEXT, index_state INTEGER DEFAULT 0, filter_action INTEGER DEFAULT 0,
filter_sub_action INTEGER DEFAULT 0, date_updated INTEGER, retry_count INTEGER
"""
CHAT_COLUMNS = """
ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT UNIQUE NOT NULL, style INTEGER, state INTEGER, account_id TEXT,
properties BLOB, chat_identifier TEXT, service_name TEXT, room_name TEXT, account_login TEXT,
is_archived INTEGER DEFAULT 0, last_addressed_handle TEXT, display_name TEXT, group_id TEXT,
is_filtered INTEGER DEFAULT 0, successful_query INTEGER, engram_id TEXT, server_change_token TEXT,
ck_sync_state INTEGER DEFAULT 0, original_group_id TEXT, last_read_message_timestamp INTEGER DEFAULT 0,
cloudkit_record_id TEXT, last_addressed_sim_id TEXT, is_blackholed INTEGER DEFAULT 0,
syndication_date INTEGER DEFAULT 0, syndication_type INTEGER DEFAULT 0, is_recovered INTEGER DEFAULT 0
"""
HANDLE_COLUMNS = """
ROWID INTEGER PRIMARY KEY AUTOINCREMENT UNIQUE, id TEXT NOT NULL, country TEXT, service TEXT NOT NULL,
uncanonicalized_id TEXT, person_centric_id TEXT, UNIQUE (id, service)
"""
OTHER_TABLES = """
CREATE TABLE _SqliteDatabaseProperties (key TEXT, value TEXT, UNIQUE(key));
CREATE TABLE deleted_messages (ROWID INTEGER PRIMARY KEY AUTOINCREMENT UNIQUE, guid TEXT NOT NULL);
CREATE TABLE chat_handle_join (chat_id INTEGER REFERENCES chat (ROWID) ON DELETE CASCADE,
  handle_id INTEGER REFERENCES handle (ROWID) ON DELETE CASCADE, UNIQUE(chat_id, handle_id));
CREATE TABLE chat_message_join (chat_id INTEGER REFERENCES chat (ROWID) ON DELETE CASCADE,
  message_id INTEGER REFERENCES message (ROWID) ON DELETE CASCADE, message_date INTEGER DEFAULT 0,
  PRIMARY KEY (chat_id, message_id));
CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT UNIQUE NOT NULL,
  created_date INTEGER DEFAULT 0, start_date INTEGER DEFAULT 0, filename TEXT, uti TEXT, mime_type TEXT,
  transfer_state INTEGER DEFAULT 0, is_outgoing INTEGER DEFAULT 0, user_info BLOB, transfer_name TEXT,
  total_bytes INTEGER DEFAULT 0, is_sticker INTEGER DEFAULT 0, hide_attachment INTEGER DEFAULT 0);
CREATE TABLE message_attachment_join (message_id INTEGER REFERENCES message (ROWID) ON DELETE CASCADE,
  attachment_id INTEGER REFERENCES attachment (ROWID) ON DELETE CASCADE, UNIQUE(message_id, attachment_id));
CREATE INDEX message_idx_date ON message(date);
CREATE INDEX message_idx_handle_id ON message(handle_id);
CREATE INDEX chat_message_join_idx_message_id_only ON chat_message_join(message_id);
CREATE INDEX chat_idx_chat_identifier ON chat(chat_identifier);
CREATE INDEX chat_handle_join_idx_handle_id ON chat_handle_join(handle_id);
"""

# Columns that older versions of macOS do not have.
MISSING_ON = {
    "modern": {"message": set(), "chat": set()},
    # about macOS 10.13 to 12: no edits, no unsend, no scheduled messages, no thread replies
    "older": {
        "message": set("""is_corrupt reply_to_guid sort_id is_spam has_unseen_mention thread_originator_guid
            thread_originator_part syndication_ranges synced_syndication_ranges was_delivered_quietly
            did_notify_recipient date_retracted date_edited was_detonated part_count is_stewie is_kt_verified is_sos
            is_critical bia_reference_id fallback_hash associated_message_emoji is_pending_satellite_send needs_relay
            schedule_type schedule_state sent_or_received_off_grid date_recovered is_time_sensitive ck_chat_id
            index_state filter_action filter_sub_action date_updated retry_count""".split()),
        "chat": set("""original_group_id last_read_message_timestamp cloudkit_record_id last_addressed_sim_id
            is_blackholed syndication_date syndication_type is_recovered engram_id server_change_token
            ck_sync_state""".split()),
    },
}
# about OS X 10.8 to 10.11: no tapbacks at all, and dates in whole seconds
MISSING_ON["ancient"] = {
    "message": MISSING_ON["older"]["message"] | set("""associated_message_guid associated_message_type
        balloon_bundle_id payload_data expressive_send_style_id associated_message_range_location
        associated_message_range_length time_expressive_send_played message_summary_info ck_sync_state ck_record_id
        ck_record_change_tag destination_caller_id message_action_type message_source""".split()),
    "chat": MISSING_ON["older"]["chat"] | {"group_id", "is_filtered", "successful_query", "last_addressed_handle"},
}


def _split_columns(ddl: str):
    out, depth, cur = [], 0, ""
    for ch in " ".join(ddl.split()):
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def create_schema(conn: sqlite3.Connection, macos: str = "modern", drop_message=(), drop_chat=()):
    missing = MISSING_ON[macos]
    for table, ddl, drop in (("message", MESSAGE_COLUMNS, missing["message"] | set(drop_message)),
                             ("chat", CHAT_COLUMNS, missing["chat"] | set(drop_chat)),
                             ("handle", HANDLE_COLUMNS, set())):
        cols = [c for c in _split_columns(ddl) if c.split()[0] not in drop]
        conn.execute("CREATE TABLE %s (%s)" % (table, ", ".join(cols)))
    conn.executescript(OTHER_TABLES)


# --------------------------------------------------------------------------------------------
# The people, the conversations, the rows
# --------------------------------------------------------------------------------------------

@dataclass(eq=False)
class Person:
    label: str                      # what the report must call them ("Unsaved ·0142" for a stranger)
    handles: list                   # phone numbers / emails as Messages stores them
    saved: bool = True
    first: Optional[str] = None     # the name used in labels of unnamed groups

    def __repr__(self):
        return "<%s>" % self.label


@dataclass(eq=False)
class Convo:
    key: str
    kind: str                       # 'direct' | 'group'
    fate: str = COUNTED             # or why every message in it is left out
    person: Optional[Person] = None
    name: Optional[str] = None      # group: the display name
    members: list = field(default_factory=list)
    chats: dict = field(default_factory=dict)       # (identifier, service) or index -> chat ROWID


@dataclass(eq=False)
class Row:
    id: int
    convo: Optional[Convo]
    sender: Optional[Person]        # None = the owner of the Mac
    utc: float
    local: datetime
    text: str
    words: int
    emojis: tuple
    fate: str
    tag: str
    service: Optional[str]
    joins: int = 1                  # how many chats the row is joined to
    same_as: Optional[int] = None   # the row this one repeats (either copy may be the one that is kept)

    @property
    def from_me(self):
        return self.sender is None

    @property
    def outcome(self):
        if self.fate != COUNTED:
            return self.fate
        return self.convo.fate if self.convo else "orphan"


ME = None
PLAIN_WORDS = re.compile(r"[A-Za-z][A-Za-z'’]*(?: [A-Za-z][A-Za-z'’]*)*")


class FakeMac:
    """Build with card()/direct()/group()/send(), then write(folder) and expected(year)."""

    def __init__(self, tz="America/Chicago", now=None, seed=2026, macos="modern",
                 me_phone="+12025550100", me_email="riley@example.com", me_card=True, contact_ent=22,
                 drop_message=(), drop_chat=()):
        self.tz_name, self.tz = tz, ZoneInfo(tz)
        self.now = now or datetime(2026, 6, 15, 12, 0, tzinfo=self.tz)
        self.rng = random.Random(seed)
        self.macos, self.contact_ent = macos, contact_ent
        self.drop_message, self.drop_chat = tuple(drop_message), tuple(drop_chat)
        self.me_phone, self.me_email = me_phone, me_email
        self.cards, self.rows, self.convos = [], [], []
        self._handles, self._chats, self._messages = {}, [], []
        self._cmj, self._chj, self._attachments = [], [], []
        self._used = defaultdict(set)
        self._said = defaultdict(list)          # (conversation, sender, text) -> [(when, service)]
        if me_card:
            self.cards.append(dict(first="Riley", last="Example", nickname=None, org=None,
                                   phones=[me_phone], emails=[me_email], source=0, me=True))

    # -- time ---------------------------------------------------------------------------------
    def local(self, y, mo, d, h=12, mi=0, s=0, us=0, fold=0):
        return datetime(y, mo, d, h, mi, s, us, tzinfo=self.tz, fold=fold)

    # -- address book -------------------------------------------------------------------------
    def card(self, first=None, last=None, phones=(), emails=(), nickname=None, org=None, source=0, suffix=None):
        self.cards.append(dict(first=first, last=last, nickname=nickname, org=org, suffix=suffix,
                               phones=list(phones), emails=list(emails), source=source, me=False))

    def saved(self, first, last, handle, card_phone=None, more_handles=(), source=0):
        """A saved contact. `card_phone` is how the number is written on the card."""
        handles = [handle] + list(more_handles)
        phones = [h for h in handles if "@" not in h]
        if card_phone:
            phones[0] = card_phone
        self.card(first, last, phones, [h for h in handles if "@" in h], source=source)
        return Person(" ".join(x for x in (first, last) if x), handles, True, first)

    @staticmethod
    def stranger(handle):
        digits = re.sub(r"\D", "", handle)
        label = "Unsaved email" if "@" in handle else "Unsaved ·" + digits[-4:]
        return Person(label, [handle], saved=False)

    # -- chats --------------------------------------------------------------------------------
    def _handle(self, ident, service):
        key = (ident, service)
        if key not in self._handles:
            self._handles[key] = len(self._handles) + 1
        return self._handles[key]

    def _chat(self, **cols):
        cols["ROWID"] = len(self._chats) + 1
        cols.setdefault("state", 3)
        self._chats.append(cols)
        return cols["ROWID"]

    def direct(self, person, fate=COUNTED):
        convo = Convo("direct:%d:%s" % (len(self.convos), person.handles[0]), "direct", fate, person, members=[person])
        self.convos.append(convo)
        return convo

    def _direct_chat(self, convo, ident, service, style=45):
        key = (ident, service)
        if key not in convo.chats:
            # macOS 26 writes 'any;-;', earlier versions write the service name
            guid = "%s;-;%s" % (service if len(self._chats) % 3 else "any%d" % len(self._chats), ident)
            cid = self._chat(guid=guid, style=style, chat_identifier=ident, service_name=service, room_name=None,
                             display_name="", group_id=str(uuid.UUID(int=self.rng.getrandbits(128))))
            convo.chats[key] = cid
            self._chj.append((cid, self._handle(ident, service)))
        return convo.chats[key]

    def group(self, name, members, fate=COUNTED, service="iMessage", group_id=None, style=43):
        convo = Convo("group:%d:%s" % (len(self.convos), name), "group", fate, None, name, list(members))
        self.convos.append(convo)
        self.group_chat(convo, service=service, group_id=group_id, style=style)
        return convo

    def group_chat(self, convo, service="iMessage", group_id=None, style=43, name=False, members=None):
        """Another chat row for the same group (an SMS copy, a copy made by a re-install...)."""
        n = len(self._chats) + 1
        # Group identifiers do not always start with 'chat'
        ident = "chat%015d" % self.rng.randrange(10 ** 15) if n % 3 else "%032x" % self.rng.getrandbits(128)
        gid = group_id or str(uuid.UUID(int=self.rng.getrandbits(128))).upper()
        shown = convo.name if name is False else name
        cid = self._chat(guid="%s;+;%s" % (service, ident), style=style, chat_identifier=ident, service_name=service,
                         room_name=ident if n % 2 else None, display_name=shown or "", group_id=gid)
        convo.chats[len(convo.chats)] = cid
        for p in (members if members is not None else convo.members):
            self._chj.append((cid, self._handle(p.handles[0], service)))
        return cid

    # -- messages -----------------------------------------------------------------------------
    def send(self, convo, sender, at, text, words=None, emojis=(), *, service=None, via=None, how="blob",
             attachments=0, fate=COUNTED, tag="chatter", also_in=(), seconds=None, style=45, mutable=None,
             same_as=None, **columns):
        """Add one row of `message`.

        sender   ME or a Person.
        at       timezone-aware datetime.
        words    how many words the owner wrote (needed when it is not just plain words).
        how      where the text is stored: 'blob' (usual today), 'text', 'both', or 'none'.
        via      direct: the handle used; group: index of the chat row.
        fate     COUNTED, or the reason this row must be left out.
        also_in  more (via, service) pairs: the same row joined to further chats.
        """
        rid = len(self._messages) + 1
        service = service or "iMessage"
        utc = at.timestamp()
        if words is None:
            if PLAIN_WORDS.fullmatch(text or ""):
                words = len(text.split())
            elif sender is ME and fate == COUNTED and (convo is None or convo.fate == COUNTED):
                raise ValueError("say how many words are in %r" % text)
            else:
                words = 0

        chats, handle = [], 0
        if convo is not None and convo.kind == "direct":
            ident = via or convo.person.handles[0]
            chats.append(self._direct_chat(convo, ident, service, style))
            for ident2, service2 in also_in:
                chats.append(self._direct_chat(convo, ident2, service2))
            # Sent rows carry the other person's handle most of the time, and 0 otherwise
            if sender is not ME or rid % 4:
                handle = self._handle(ident, service)
        elif convo is not None:
            index = via or 0
            chats.append(convo.chats[index])
            chats += [convo.chats[i] for i, _service in also_in]
            if sender is not ME:
                handle = self._handle(sender.handles[0], service)
            elif rid % 9 == 0 and convo.members:       # older versions fill it in for sent rows too
                handle = self._handle(convo.members[0].handles[0], service)

        if seconds is None:
            seconds = self.macos == "ancient"
        cocoa = utc - COCOA_EPOCH
        stamp = int(cocoa) if seconds else int(round(cocoa * 1000)) * 1000000 + (rid * 7919) % 1000000
        blob = typedstream(text, bool(rid % 5 == 0) if mutable is None else mutable) if how in ("blob", "both") else None
        row = dict(
            ROWID=rid, guid=str(uuid.UUID(int=self.rng.getrandbits(128))).upper(),
            text=text if how in ("text", "both") else None, attributedBody=blob, handle_id=handle, service=service,
            account=("p:" + self.me_phone) if rid % 3 else ("e:" + self.me_email),
            destination_caller_id=self.me_phone if rid % 7 else self.me_email,
            date=stamp, date_read=0, date_delivered=0, is_from_me=int(sender is ME), is_sent=int(sender is ME),
            is_delivered=1, is_finished=1, is_read=1, cache_has_attachments=int(attachments > 0),
            part_count=1, version=10)
        row.update(columns)
        self._messages.append(row)
        for i in range(attachments):
            aid = len(self._attachments) + 1
            self._attachments.append((aid, "at_%d_%s" % (i, row["guid"]), "~/Library/Messages/Attachments/x/IMG_%04d.HEIC" % aid,
                                      "image/heic", int(sender is ME), rid))
        for cid in chats:
            self._cmj.append((cid, rid, stamp))
        ledger = Row(rid, convo, sender, utc, at.astimezone(self.tz), text or "", words, tuple(emojis),
                     fate, tag, service, max(1, len(chats)), same_as)
        self.rows.append(ledger)
        if convo is not None and fate == COUNTED:
            self._used[convo.key].add(int(utc))
            self._said[convo.key, sender, text].append((utc, service))
        return ledger

    def _repeats(self, convo, sender, text, utc, service):
        """Whether these words were said within the hour on another service, which is what a re-send looks like."""
        return any(abs(utc - t) <= 3700 and other != service for t, other in self._said[convo.key, sender, text])

    def _free(self, convo, at):
        """Move forward until no message of this conversation is within two seconds."""
        used = self._used[convo.key]
        t = int(at.timestamp())
        while any((t + d) in used for d in (-2, -1, 0, 1, 2)):
            t += 3
        return datetime.fromtimestamp(t, timezone.utc).astimezone(self.tz)

    def chatter(self, convo, first, last, count, voices, hours, lines, services=("iMessage",), vias=(None,), tag="chatter"):
        """`count` everyday messages between two dates. voices/hours: {who or hour: weight}."""
        names, weights = list(voices), list(voices.values())
        hour_list, hour_weights = list(hours), list(hours.values())
        span, made, previous = (last - first).days, 0, None
        while made < count:
            day = first + timedelta(days=self.rng.randint(0, span))
            hour = self.rng.choices(hour_list, hour_weights)[0]
            at = self.local(day.year, day.month, day.day, hour, self.rng.randint(0, 59), self.rng.randint(0, 59))
            service, via = self.rng.choice(services), self.rng.choice(vias)
            for _ in range(min(count - made, self.rng.randint(2, 11))):
                who = self.rng.choices(names, weights)[0]
                text, n_words, emo = self.rng.choice(lines)
                if text == previous:
                    continue
                previous = text
                at = self._free(convo, at)
                if at >= self.now:
                    break
                if self._repeats(convo, who, text, at.timestamp(), service):
                    continue
                self.send(convo, who, at, text, n_words, emo, service=service, via=via, tag=tag,
                          how=("both", "blob", "blob", "blob", "text")[self.rng.randrange(5)])
                made += 1
                at = datetime.fromtimestamp(at.timestamp() + self.rng.choice((4, 9, 21, 48, 95, 180, 400, 1500)),
                                            timezone.utc).astimezone(self.tz)

    # -- the right answers --------------------------------------------------------------------
    def counted(self, year=None):
        return [r for r in self.rows if r.outcome == COUNTED and (year is None or r.local.year == year)]

    def group_label(self, convo):
        """(label, exact). exact is False when only 'no private details in it' is promised."""
        if convo.name:
            return convo.name, True
        said = Counter(r.sender for r in self.rows if r.convo is convo and r.outcome == COUNTED and r.sender)
        saved = sorted((p for p in convo.members if p.saved), key=lambda p: -said[p])
        if not saved:
            return "", False
        shown = saved[:3]
        ranks = [said[p] for p in saved[:4]]
        assert len(set(ranks)) == len(ranks), "two members of %s are equally active" % convo.key
        more = len(convo.members) - len(shown)
        return ", ".join(p.first for p in shown) + (" + %d more" % more if more else ""), True

    def expected(self, year=None):
        """Every number the report must show, for all time or for one calendar year."""
        rows = sorted(self.counted(year), key=lambda r: r.utc)
        direct = [r for r in rows if r.convo.kind == "direct"]
        group = [r for r in rows if r.convo.kind == "group"]

        def split(rs):
            sent = sum(r.from_me for r in rs)
            return {"total": len(rs), "sent": sent, "received": len(rs) - sent}

        def winners(counter):
            top = max(counter.values()) if counter else None
            return sorted((k for k, v in counter.items() if v == top), key=str), top

        out = {"year": year, "ids": sorted(r.id for r in rows), **split(rows)}
        out["direct"], out["group"] = split(direct), split(group)

        people = defaultdict(list)
        for r in direct:
            people[id(r.convo.person)].append(r)
        out["people"] = [{"label": rs[0].convo.person.label, "saved": rs[0].convo.person.saved, **split(rs),
                          "first": rs[0].local.date().isoformat(), "last": rs[-1].local.date().isoformat()}
                         for rs in people.values()]
        out["direct"]["people"] = len(people)

        groups = defaultdict(list)
        for r in group:
            groups[r.convo.key].append(r)
        out["groups"] = []
        for rs in groups.values():
            label, exact = self.group_label(rs[0].convo)
            out["groups"].append({"label": label, "exact": exact, "named": bool(rs[0].convo.name), **split(rs),
                                  "members": len(rs[0].convo.members),
                                  "first": rs[0].local.date().isoformat(), "last": rs[-1].local.date().isoformat()})
        out["groups"].sort(key=lambda g: -g["total"])
        out["group"]["chats"] = len(groups)
        out["group"]["your_share"] = out["group"]["sent"] / len(group) if group else None
        talk = Counter(r.sender for r in group if r.sender and r.sender.saved)
        best, n = winners(talk)
        out["top_talker"] = [{"name": p.label, "count": n,
                              "chats": len({r.convo.key for r in group if r.sender is p})} for p in best]

        if rows:
            days = [r.local.date() for r in rows]
            out["first_date"], out["last_date"] = days[0].isoformat(), days[-1].isoformat()
            out["days_in_range"] = (days[-1] - days[0]).days + 1
            out["active_days"] = len(set(days))
            out["years_covered"] = len({d.year for d in days})
            per_day = Counter(days)
            out["busiest_day"] = []
            for d in winners(per_day)[0]:
                that = [r for r in rows if r.local.date() == d]
                per_convo = Counter(id(r.convo.person) if r.convo.kind == "direct" else r.convo.key for r in that)
                keys, top = winners(per_convo)
                for k in keys:
                    c = next(r.convo for r in that if k in (r.convo.key, id(r.convo.person)))
                    out["busiest_day"].append({
                        "date": d.isoformat(), "count": per_day[d],
                        "direct_count": sum(r.convo.kind == "direct" for r in that),
                        "group_count": sum(r.convo.kind == "group" for r in that),
                        "top_kind": "person" if c.kind == "direct" else "group",
                        "top_contact": c.person.label if c.kind == "direct" else self.group_label(c)[0],
                        "top_contact_count": top})

        out["hours"] = [sum(r.local.hour == h for r in rows) for h in range(24)]
        out["weekdays"] = [sum(r.local.weekday() == d for r in rows) for d in range(7)]
        out["most_active_hour"] = [h for h in range(24) if rows and out["hours"][h] == max(out["hours"])]
        out["most_active_weekday"] = [DAY_NAMES[d] for d in range(7) if rows and out["weekdays"][d] == max(out["weekdays"])]
        out["late_night_pct"] = sum(r.local.hour < 4 for r in rows) / len(rows) if rows else None
        mine = [r for r in rows if r.from_me]
        out["late_night_pct_sent"] = sum(r.local.hour < 4 for r in mine) / len(mine) if mine else None
        out["words_sent"] = sum(r.words for r in mine)
        emo = Counter(e for r in mine for e in r.emojis)
        out["emojis_sent"] = dict(emo)
        out["emoji_texts"] = dict(Counter(e for r in mine for e in set(r.emojis)))
        out["top_emoji"] = [{"emoji": e, "count": emo[e], "texts": out["emoji_texts"][e]} for e in winners(out["emoji_texts"])[0]]
        out["years"] = {str(y): split([r for r in rows if r.local.year == y]) for y in sorted({r.local.year for r in rows})}

        # Replies: the previous message with that person came from the other side less than a day ago
        you, them = [], []
        for rs in people.values():
            for a, b in zip(rs, rs[1:]):
                gap = b.utc - a.utc
                if a.from_me != b.from_me and 0 < gap < 86400:
                    (you if b.from_me else them).append(gap / 60)
        out["reply_counts"] = {"you": len(you), "them": len(them)}
        out["median_reply_min_you"] = statistics.median(you) if you else None
        out["median_reply_min_them"] = statistics.median(them) if them else None

        # Longest run of days on which both sides of a direct chat wrote
        out["longest_streak"], best_run = [], 0
        for rs in people.values():
            both = sorted({r.local.date() for r in rs if r.from_me} & {r.local.date() for r in rs if not r.from_me})
            start = prev = None
            for d in both + [date.max]:
                if prev is not None and (d - prev).days == 1:
                    prev = d
                    continue
                if prev is not None:
                    n = (prev - start).days + 1
                    if n >= best_run:
                        if n > best_run:
                            best_run, out["longest_streak"] = n, []
                        out["longest_streak"].append({"contact": rs[0].convo.person.label, "days": n,
                                                      "start": start.isoformat(), "end": prev.isoformat()})
                start = prev = d

        out["monthly_top"] = {}
        for m in range(1, 13):
            c = Counter(r.convo.person.label for r in direct if r.local.month == m)
            if year is not None and c:
                names, n = winners(c)
                out["monthly_top"][m] = {"names": names, "count": n}

        out["left_out"] = dict(Counter(r.outcome for r in self.rows
                                       if r.outcome != COUNTED and year in (None, r.local.year)))
        return out

    def check(self):
        """The generator's own sanity checks: the scenarios really are what their fate claims."""
        by_convo = defaultdict(list)
        for r in self.rows:
            if r.fate == COUNTED and r.convo:
                by_convo[r.convo.key].append(r)
        for c in self.convos:
            rs = by_convo[c.key]
            sent = sum(r.from_me for r in rs)
            got = len(rs) - sent
            if c.kind == "direct":
                two_way = bool(rs) and min(sent, got) >= 0.05 * len(rs)
                digits = re.sub(r"\D", "", c.person.handles[0])
                real = "@" in c.person.handles[0] or (c.person.handles[0].startswith("+") and len(digits) > 6)
                if not c.person.saved:
                    two_way = two_way and min(sent, got) >= 3 and real
                if c.fate in (COUNTED, "one_sided", "unnamed"):
                    assert two_way == (c.fate == COUNTED), (c.key, c.fate, sent, got)
            else:
                known = sent > 0 or any(p.saved for p in c.members)
                assert known == (c.fate == COUNTED), (c.key, c.fate, sent)
            # No accidental "same text again on another service": up to an hour later when an iMessage
            # is followed by RCS or SMS, two minutes otherwise
            rank, seen = {"iMessage": 2, "RCS": 1}, {}
            for r in sorted(rs, key=lambda r: r.utc):
                k = (r.sender, r.text)
                if r.text and k in seen and r.service and seen[k].service not in (None, r.service):
                    fallback = rank.get(r.service, 0) < rank.get(seen[k].service, 0)
                    assert r.utc - seen[k].utc >= (3600 if fallback else 120), "accidental re-send in %s" % c.key
                seen[k] = r

    # -- writing ------------------------------------------------------------------------------
    def write_chat_db(self, path, wal=False):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        conn = sqlite3.connect(str(path))
        create_schema(conn, self.macos, self.drop_message, self.drop_chat)
        if wal:
            conn.commit()
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA wal_autocheckpoint=0")

        def insert(table, dicts):
            have = {c[1] for c in conn.execute("PRAGMA table_info(%s)" % table)}
            for d in dicts:
                cols = [c for c in d if c in have]
                conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ",".join(cols), ",".join("?" * len(cols))),
                             [d[c] for c in cols])

        for (ident, service), hid in self._handles.items():
            conn.execute("INSERT INTO handle (ROWID, id, country, service) VALUES (?,?,?,?)", (hid, ident, "us", service))
        insert("chat", self._chats)
        insert("message", self._messages)
        conn.executemany("INSERT OR IGNORE INTO chat_handle_join VALUES (?,?)", self._chj)
        conn.executemany("INSERT INTO chat_message_join (chat_id, message_id, message_date) VALUES (?,?,?)", self._cmj)
        conn.executemany("INSERT INTO attachment (ROWID, guid, filename, mime_type, is_outgoing) VALUES (?,?,?,?,?)",
                         [a[:5] for a in self._attachments])
        conn.executemany("INSERT INTO message_attachment_join VALUES (?,?)", [(a[5], a[0]) for a in self._attachments])
        conn.commit()
        if wal:
            return conn          # keep it open: closing would fold the -wal file back in
        conn.close()
        return path

    def write_address_book(self, folder):
        """AddressBook-v22.abcddb, once at the top (local contacts) and once per account."""
        folder = Path(folder)
        sources = sorted({c["source"] for c in self.cards} | {0})
        for s in sources:
            sub = folder if s == 0 else folder / "Sources" / str(uuid.UUID(int=s))
            sub.mkdir(parents=True, exist_ok=True)
            path = sub / "AddressBook-v22.abcddb"
            if path.exists():
                path.unlink()
            _write_abcddb(path, [c for c in self.cards if c["source"] == s], self.contact_ent)
        return folder

    def write(self, home, address_book=True):
        """Lay the files out the way they are in a home folder. Returns {'home', 'db', 'address_book'}."""
        home = Path(home)
        db = self.write_chat_db(home / "Library/Messages/chat.db")
        book = home / "Library/Application Support/AddressBook"
        if address_book:
            self.write_address_book(book)
        return {"home": home, "db": db, "address_book": book}


RECORD_COLUMNS = """Z_PK INTEGER PRIMARY KEY, Z_ENT INTEGER, Z_OPT INTEGER, ZDISPLAYFLAGS INTEGER,
ZCONTACTINDEX INTEGER, ZCONTAINER1 INTEGER, ZCONTAINERWHERECONTACTISME INTEGER, ZSHARECOUNT INTEGER,
ZTYPE INTEGER, ZINFO INTEGER, ZME INTEGER, Z22_ME INTEGER, ZCREATIONDATE TIMESTAMP, ZMODIFICATIONDATE TIMESTAMP,
ZUNIQUEID VARCHAR, ZNAME VARCHAR, ZNAMENORMALIZED VARCHAR, ZDEPARTMENT VARCHAR, ZFIRSTNAME VARCHAR,
ZJOBTITLE VARCHAR, ZLASTNAME VARCHAR, ZLINKID VARCHAR, ZMAIDENNAME VARCHAR, ZMIDDLENAME VARCHAR, ZNICKNAME VARCHAR,
ZORGANIZATION VARCHAR, ZPHONETICFIRSTNAME VARCHAR, ZPHONETICLASTNAME VARCHAR, ZSORTINGFIRSTNAME VARCHAR,
ZSORTINGLASTNAME VARCHAR, ZSUFFIX VARCHAR, ZTITLE VARCHAR, ZNAME1 VARCHAR, ZIMAGEDATA BLOB, ZTHUMBNAILIMAGEDATA BLOB"""


def _write_abcddb(path, cards, contact_ent):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE ZABCDRECORD (%s)" % RECORD_COLUMNS)
    conn.execute("""CREATE TABLE ZABCDPHONENUMBER (Z_PK INTEGER PRIMARY KEY, Z_ENT INTEGER, Z_OPT INTEGER,
        ZISPRIMARY INTEGER, ZORDERINGINDEX INTEGER, ZOWNER INTEGER, Z22_OWNER INTEGER, ZAREACODE VARCHAR,
        ZCOUNTRYCODE VARCHAR, ZEXTENSION VARCHAR, ZFULLNUMBER VARCHAR, ZLABEL VARCHAR, ZLASTFOURDIGITS VARCHAR,
        ZLOCALNUMBER VARCHAR, ZUNIQUEID VARCHAR)""")
    conn.execute("""CREATE TABLE ZABCDEMAILADDRESS (Z_PK INTEGER PRIMARY KEY, Z_ENT INTEGER, Z_OPT INTEGER,
        ZISPRIMARY INTEGER, ZORDERINGINDEX INTEGER, ZOWNER INTEGER, Z22_OWNER INTEGER, ZADDRESS VARCHAR,
        ZADDRESSNORMALIZED VARCHAR, ZLABEL VARCHAR, ZUNIQUEID VARCHAR)""")
    conn.execute("CREATE TABLE Z_PRIMARYKEY (Z_ENT INTEGER PRIMARY KEY, Z_NAME VARCHAR, Z_SUPER INTEGER, Z_MAX INTEGER)")
    # Entity numbers move between versions of macOS; Z_PRIMARYKEY is the only reliable map
    e = contact_ent
    conn.executemany("INSERT INTO Z_PRIMARYKEY VALUES (?,?,?,0)",
                     [(11, "ABCDEmailAddress", 0), (15, "ABCDPhoneNumber", 0), (e - 5, "ABCDRecord", 0),
                      (e - 3, "ABCDGroup", e - 4), (e, "ABCDContact", e - 5), (e + 2, "ABCDInfo", e - 5)])
    # Rows that are not people: the account's info record and a contact group
    conn.execute("INSERT INTO ZABCDRECORD (Z_PK, Z_ENT, ZNAME, ZUNIQUEID) VALUES (1, ?, NULL, 'info')", (e + 2,))
    conn.execute("INSERT INTO ZABCDRECORD (Z_PK, Z_ENT, ZNAME, ZUNIQUEID) VALUES (2, ?, 'Friends', 'group')", (e - 3,))
    pk, phone_pk, mail_pk = 2, 0, 0
    for c in cards:
        pk += 1
        conn.execute("""INSERT INTO ZABCDRECORD (Z_PK, Z_ENT, Z_OPT, ZDISPLAYFLAGS, ZUNIQUEID, ZFIRSTNAME, ZLASTNAME,
                        ZNICKNAME, ZORGANIZATION, ZSUFFIX, ZCONTAINERWHERECONTACTISME) VALUES (?,?,1,?,?,?,?,?,?,?,?)""",
                     (pk, e, int(bool(c["org"] and not c["first"])), "%s:ABPerson" % uuid.UUID(int=pk + 1000 * c["source"]),
                      c["first"], c["last"], c["nickname"], c["org"], c.get("suffix"), 1 if c["me"] else None))
        if c["me"]:
            conn.execute("UPDATE ZABCDRECORD SET ZME = ?, Z22_ME = ? WHERE Z_PK = 1", (pk, e))
        for i, n in enumerate(c["phones"]):
            phone_pk += 1
            conn.execute("""INSERT INTO ZABCDPHONENUMBER (Z_PK, Z_ENT, ZORDERINGINDEX, ZOWNER, Z22_OWNER, ZFULLNUMBER,
                            ZLABEL, ZLASTFOURDIGITS) VALUES (?,15,?,?,?,?,'_$!<Mobile>!$_',?)""",
                         (phone_pk, i, pk, e, n, re.sub(r"\D", "", n)[-4:]))
        for i, a in enumerate(c["emails"]):
            mail_pk += 1
            conn.execute("""INSERT INTO ZABCDEMAILADDRESS (Z_PK, Z_ENT, ZORDERINGINDEX, ZOWNER, Z22_OWNER, ZADDRESS,
                            ZADDRESSNORMALIZED, ZLABEL) VALUES (?,11,?,?,?,?,?,'_$!<Home>!$_')""",
                         (mail_pk, i, pk, e, a, a.lower()))
    conn.commit()
    conn.close()


# --------------------------------------------------------------------------------------------
# The demo history
# --------------------------------------------------------------------------------------------

# (text, words, emoji) - written out by hand, so nothing has to be counted by a regex
SMALL_TALK = [
    ("running ten minutes late", 4, ()), ("grab oat milk on the way home", 7, ()),
    ("did you see the lighthouse photos?", 6, ()), ("the kettle finally gave up", 5, ()),
    ("I'm bringing the good blanket", 5, ()), ("don't forget the train tickets", 5, ()),
    ("we’re nearly at the harbor", 5, ()), ("that soup was excellent", 4, ()),
    ("what a terrible parking spot", 5, ()), ("sounds wonderful, count me in", 5, ()),
    ("ok", 1, ()), ("yes please", 2, ()), ("who has the spare keys?", 5, ()),
    ("I feel sad about the garden", 6, ()), ("happy birthday to the dog", 5, ()),
    ("https://example.com/menu?table=4", 0, ()), ("this one https://example.com/a-b", 2, ()),
    ("laughing so hard 😂", 3, ("😂",)), ("😂😂", 0, ("😂", "😂")), ("love it ❤️", 2, ("❤️",)),
    ("love this ❤", 2, ("❤️",)), ("nice one 👍🏽", 2, ("👍",)), ("on it 👍", 2, ("👍",)),
]
GROUP_TALK = SMALL_TALK[:19] + [
    ("party at noon 🎉", 3, ("🎉",)), ("we did it 🎉🎉", 3, ("🎉", "🎉")), ("who is driving on Saturday?", 5, ()),
    ("I vote for the lake", 5, ()), ("tent or cabin?", 3, ()), ("🎉", 0, ("🎉",)),
]
EVENING = {8: 2, 13: 2, 18: 4, 20: 6, 21: 10, 22: 7, 0: 1, 1: 1, 2: 1}
LUNCH = {9: 2, 11: 4, 12: 14, 13: 4, 17: 3, 19: 3}
NIGHT = {23: 4, 0: 6, 1: 6, 2: 3, 3: 2, 15: 2}


def demo(tz="America/Chicago", macos="modern", seed=2026):
    """The main test history: about 6,000 messages, every kind of row the spec talks about."""
    m = FakeMac(tz=tz, macos=macos, seed=seed)
    L = m.local

    # -- people -------------------------------------------------------------------------------
    ana = m.saved("Ana", "Castellan", "+12025550101", "(202) 555-0101", ["ana.castellan@example.com"])
    ben = m.saved("Ben", "Okoro", "+12025550102", "202-555-0102", source=1)
    m.card("Ben", "Okoro", ["+1 202 555 0102"], source=2)                        # the same card in a second account
    cy = m.saved("Cy", "Lindqvist", "+447700900103", "07700 900103", source=1)     # UK national format
    zoe = m.saved("Zoë", "Müller", "+447700900104", "+44 (0)7700 900104", source=1)
    eli = m.saved("Eli", "Marchetti", "+447700900105", "+44 7700 900105", source=2)
    noor = m.saved("نور", "حداد", "+447700900106", "+44 7700 900106", source=1)
    lin = m.saved("林小雨", None, "+12025550107", "202.555.0107", source=2)
    m.card(nickname="Coach Fern", phones=["312-555-0108"], source=1)
    fern = Person("Coach Fern", ["+13125550108"], True, "Coach Fern")
    m.card(org="Harbor Dental", phones=["1-312-555-0109"], source=1)
    dental = Person("Harbor Dental", ["+13125550109"], True, "Harbor Dental")
    bobby = m.saved("<b>Bobby</b>", '& "Tables"', "+13125550110", source=1)
    siobhan = m.saved("Siobhán", "O'Dell", "siobhan@example.org", source=2)
    ivo = m.saved("Ivo", "Petrov", "+14155550111")
    nia = m.saved("Nia", "Sorensen", "+14155550112", more_handles=["nia@example.com"], source=1)
    omar = m.saved("Omar", "Quill", "+14155550113", source=1)
    pizza = m.saved("Corner", "Pizza", "+14155550114", source=1)
    quinn = m.saved("Quinn", "Adler", "+14155550115", source=1)
    tess = m.saved("Tess", "Moreau", "+447700900116", "07700900116", source=2)     # only ever in groups
    s = m.stranger
    extra = [s("+1312555%04d" % n) for n in range(170, 190)]

    # -- everyday direct chats -------------------------------------------------------------------
    D = {p.label: m.direct(p) for p in (ana, ben, cy, zoe, eli, noor, lin, fern, dental, bobby, siobhan, ivo, nia, omar)}

    def talk(p, first, last, n, mine=5, theirs=5, hours=EVENING, **kw):
        m.chatter(D[p.label], first, last, n, {ME: mine, p: theirs}, hours, SMALL_TALK, **kw)

    talk(ana, date(2023, 3, 1), date(2023, 12, 20), 160)
    talk(ana, date(2024, 1, 10), date(2024, 12, 20), 260, vias=(None, "ana.castellan@example.com"))
    talk(ana, date(2025, 1, 10), date(2025, 12, 20), 420, services=("iMessage", "iMessage", "SMS"))
    talk(ana, date(2026, 1, 5), date(2026, 6, 10), 380, vias=(None, "ana.castellan@example.com"))
    talk(ben, date(2023, 2, 1), date(2023, 12, 20), 420)
    talk(ben, date(2024, 1, 10), date(2024, 12, 20), 330, mine=6, theirs=3)
    talk(ben, date(2025, 1, 10), date(2025, 12, 20), 190)
    talk(ben, date(2026, 1, 5), date(2026, 6, 10), 60)
    talk(cy, date(2023, 9, 1), date(2026, 6, 10), 210, hours=NIGHT)
    talk(zoe, date(2024, 2, 1), date(2026, 6, 10), 170)
    talk(eli, date(2025, 2, 1), date(2025, 11, 20), 90)
    talk(noor, date(2024, 5, 1), date(2026, 5, 20), 80)
    talk(lin, date(2025, 3, 1), date(2026, 5, 20), 70)
    talk(fern, date(2025, 8, 1), date(2026, 5, 20), 40)
    talk(dental, date(2025, 1, 10), date(2026, 5, 20), 14)
    talk(bobby, date(2026, 1, 10), date(2026, 5, 20), 50)
    talk(siobhan, date(2026, 1, 10), date(2026, 5, 20), 45)
    talk(nia, date(2026, 4, 2), date(2026, 6, 12), 230)                            # new this year

    # She writes from her email address, the answers go to her phone: together that is two-way
    for i in range(7):
        m.send(D[nia.label], nia, L(2026, 6, 1 + i, 7, 15), "writing from my laptop", via="nia@example.com", tag="second address, one-sided")
    # An iMessage to her address that went out again as a text to her phone: one message
    for i in range(3):
        t = L(2026, 6, 3 + i, 19, 40)
        one = m.send(D[nia.label], (ME, nia)[i % 2], t, "are you near the station", via="nia@example.com", tag="re-sent to the other address")
        m.send(D[nia.label], (ME, nia)[i % 2], t + timedelta(seconds=20 + i), "are you near the station", service="SMS",
               fate="duplicate", same_as=one.id, tag="re-sent to the other address (second)")
    # The same address with other capitals
    for i in range(4):
        m.send(D[siobhan.label], (ME, siobhan)[i % 2], L(2026, 5, 25 + i, 7, 15), "from the big keyboard", via="Siobhan@Example.org",
               tag="address with capitals")

    # A direct chat whose style is missing: one participant, so it is direct
    for i in range(6):
        m.send(D[fern.label], (ME, fern)[i % 2], L(2026, 2, 3, 9, i), "practice moved to field two", service="SMS",
               style=None, tag="direct chat without a style")

    # Two-way over the years, but only he wrote in 2025
    for y, who in ((2024, (ME, omar)), (2025, (omar, omar)), (2026, (ME, omar))):
        for i in range(10):
            m.send(D[omar.label], who[i % 2], L(y, 4, 2 + i, 10, 5), "still on for chess", tag="one-sided year")

    # Very old rows store whole seconds
    for i in range(12):
        m.send(D[ivo.label], (ME, ivo)[i % 2], L(2012, 11, 3, 19, i * 3), "greetings from the old phone", how="text",
               seconds=True, service="SMS", tag="date in seconds")

    # -- 40 days in a row with Ana, across the start of daylight saving -------------------------
    d = date(2026, 2, 20)
    for i in range(40):
        day = d + timedelta(days=i)
        m.send(D[ana.label], ana, m._free(D[ana.label], L(day.year, day.month, day.day, 7, 1)), "good morning sunshine", tag="streak")
        m.send(D[ana.label], ME, m._free(D[ana.label], L(day.year, day.month, day.day, 7, 6)), "morning to you", tag="streak")
    # Fifty days in a row where only Ben writes: not a streak
    for i in range(50):
        day = date(2024, 9, 1) + timedelta(days=i)
        m.send(D[ben.label], ben, m._free(D[ben.label], L(day.year, day.month, day.day, 6, 40)), "daily weather report", tag="one-sided run")

    # -- groups ----------------------------------------------------------------------------------
    u = extra
    lake_id = "3F2504E0-4F89-11D3-9A0C-0305E82C3301"
    lake = m.group("Lake House", [ana, ben, tess, u[0]], group_id=lake_id)
    # The SMS copy is from before u[0] joined: only the group_id says it is the same group
    m.group_chat(lake, service="SMS", group_id=lake_id, members=None if macos == "ancient" else [ana, ben, tess])
    book = m.group("Book Club", [cy, zoe, tess])
    m.group_chat(book)                                                              # same people, same name, new group_id
    family_a = m.group("Family", [noor, lin, eli])
    family_b = m.group("Family", [ben, siobhan, u[1]])                             # another family, same name
    five = m.group(None, [lin, eli, cy, zoe, u[0]])
    pair = m.group(None, [ana, ben])
    strangers = m.group(None, [u[2], u[3], u[4]])
    watch = m.group("Block Watch", [tess, u[5], u[6]])                              # the owner only reads it
    soccer = m.group("Pickup Soccer", [ben, cy, u[7]], style=None)                  # style missing, three people
    ski = m.group("Ski 2023", [u[8], u[9]])
    tiny = m.group("Nia Sorensen", [ana, tess])                                     # a group named like a person
    prizes = m.group("WIN PRIZES", [u[10], u[11], u[12]], fate="unknown_group")
    spam = m.group(None, [u[13], u[14], u[15], u[16]], fate="unknown_group", service="SMS")

    def crowd(g, first, last, n, voices, hours=LUNCH, **kw):
        m.chatter(g, first, last, n, voices, hours, GROUP_TALK, **kw)

    crowd(lake, date(2024, 6, 1), date(2024, 12, 20), 210, {ME: 4, ana: 3, ben: 3, tess: 6, u[0]: 4})
    crowd(lake, date(2025, 1, 10), date(2025, 12, 20), 420, {ME: 4, ana: 3, ben: 3, tess: 6, u[0]: 4}, vias=(0, 0, 1))
    crowd(lake, date(2026, 1, 5), date(2026, 6, 10), 330, {ME: 4, ana: 3, ben: 3, tess: 6, u[0]: 4}, vias=(0, 1))
    crowd(book, date(2025, 3, 1), date(2026, 6, 10), 320, {ME: 3, cy: 3, zoe: 4, tess: 6}, vias=(0, 1))
    crowd(family_a, date(2025, 1, 10), date(2026, 6, 10), 150, {ME: 2, noor: 5, lin: 2, eli: 1})
    crowd(family_b, date(2025, 1, 10), date(2026, 6, 10), 110, {ME: 3, ben: 3, siobhan: 4, u[1]: 2})
    crowd(pair, date(2025, 1, 10), date(2026, 6, 10), 90, {ME: 3, ana: 6, ben: 2})
    crowd(soccer, date(2025, 1, 10), date(2026, 6, 10), 75, {ME: 1, ben: 4, cy: 2, u[7]: 5})
    # Unnamed group: activity is set by hand so the label has one right answer in every year
    for y in (2025, 2026):
        for who, n in ((zoe, 14), (cy, 9), (eli, 5), (lin, 2), (u[0], 11), (ME, 8)):
            for i in range(n):
                m.send(five, who, m._free(five, L(y, 2, 1 + i, 12, 5)), "potluck list is growing", tag="unnamed group")
    for i in range(16):
        m.send(strangers, (ME, u[2], u[3], u[4])[i % 4], L(2026, 3, 14, 16, i), "lost dog near the canal", tag="group of strangers")
    for i in range(24):
        m.send(watch, (tess, u[5], u[6])[i % 3], L(2026, 1 + i % 5, 2 + i, 18, 5), "street sweeping tomorrow", tag="read-only group")
    for i in range(12):
        m.send(ski, (ME, u[8], u[9])[i % 3], L(2023, 1, 20, 9, i), "chairlift opens at nine", tag="old group you wrote in")
    for i in range(9):
        m.send(ski, (u[8], u[9])[i % 2], L(2026, 1, 20, 9, i), "reunion this winter", tag="old group you wrote in")
    # The SMS copy of a named group has no name of its own
    m.group_chat(book, service="SMS", name=None)
    for i in range(6):
        m.send(book, (ME, cy, zoe)[i % 3], L(2026, 4, 20, 8, i), "chapter nine tonight", via=2, service="SMS", tag="unnamed SMS copy")
    for i, who in enumerate((ana, tess, ME)):
        m.send(tiny, who, L(2026, 5, 2, 10, i), "picnic at the pond", tag="eleventh group")
    for i in range(14):
        m.send(prizes, (u[10], u[11], u[12])[i % 3], L(2026, 2, 2, 3, i), "you have won a boat", tag="spam group")
    for i in range(5):
        m.send(spam, u[13 + i % 4], L(2025, 2, 2, 3, i), "cheap roof repair", service="SMS", tag="spam group")
    # Cheers in the group: the favourite emoji overall, though not in direct chats
    for y in (2025, 2026):
        for i in range(30):
            m.send(lake, ME, m._free(lake, L(y, 4, 1 + i, 12, 20)), "🎉🎉🎉🎉", 0, ("🎉",) * 4, tag="group emoji")
    # Sixty days in a row in the group: never a streak with a person
    for i in range(60):
        day = date(2025, 5, 1) + timedelta(days=i)
        at = L(day.year, day.month, day.day, 12, 30)
        m.send(lake, ana, m._free(lake, at), "lake countdown continues", tag="group run")
        m.send(lake, ME, m._free(lake, L(day.year, day.month, day.day, 12, 41)), "counting with you", tag="group run")

    # -- the busiest days ---------------------------------------------------------------------------
    def burst(convo, day, n, who, start_hour):
        at = L(day.year, day.month, day.day, start_hour, 0)
        for i in range(n):
            at = m._free(convo, at)
            m.send(convo, who[i % len(who)], at, "fireworks on the pier", tag="busy day")
            at = datetime.fromtimestamp(at.timestamp() + 40, timezone.utc).astimezone(m.tz)

    burst(lake, date(2025, 7, 4), 110, (ME, ana, tess, ben, u[0]), 19)
    burst(D[ana.label], date(2025, 7, 4), 24, (ME, ana), 15)
    burst(D[ben.label], date(2025, 10, 10), 80, (ME, ben), 17)
    burst(D[ana.label], date(2026, 1, 17), 150, (ME, ana), 14)
    burst(lake, date(2026, 1, 17), 25, (ME, tess), 12)

    # -- turn of the year, and the hours that daylight saving skips and repeats --------------------
    for y in (2023, 2024, 2025):
        m.send(D[ben.label], ben, L(y, 12, 31, 23, 59, 59, 999000), "last one of the year", tag="new year")
        m.send(D[ben.label], ME, L(y + 1, 1, 1, 0, 0, 3), "first one of the year", tag="new year")
        m.send(lake, tess, L(y, 12, 31, 23, 59, 58), "ten nine eight", tag="new year")
        m.send(lake, ME, L(y + 1, 1, 1, 0, 0, 0), "happy new year", tag="new year")
    for y, spring, fall in ((2024, (3, 10), (11, 3)), (2025, (3, 9), (11, 2))):
        m.send(D[cy.label], cy, L(y, *spring, 1, 59, 50), "clocks about to jump", tag="daylight saving")
        m.send(D[cy.label], ME, L(y, *spring, 3, 0, 10), "and they jumped", tag="daylight saving")
        m.send(D[cy.label], cy, L(y, *fall, 1, 30, 0, fold=0), "half past one", tag="daylight saving")
        m.send(D[cy.label], ME, L(y, *fall, 1, 30, 20, fold=1), "half past one again", tag="daylight saving")

    # -- odd rows, in a direct chat and in a group ----------------------------------------------------
    for convo, friend, second_chat in ((D[ana.label], ana, ("ana.castellan@example.com", "iMessage")), (lake, ben, (1, "SMS"))):
        odd_rows(m, convo, friend, second_chat)

    # Text of every awkward length, only in attributedBody
    for i, size in enumerate((5, 127, 128, 300, 70000)):
        text = ("tide " * (size // 5 + 1))[:size]
        n = len(text.split())
        m.send(D[zoe.label], ME, L(2026, 3, 3, 15, i * 2), text, n, how="blob", mutable=False, tag="%d byte text" % size)
        m.send(D[zoe.label], zoe, L(2026, 3, 3, 15, i * 2 + 1), text, n, how="blob", mutable=True, tag="%d byte text" % size)
    m.send(D[zoe.label], zoe, L(2026, 3, 3, 16, 0), "🦊" * 32, 0, ("🦊",) * 32, tag="128 bytes of emoji")
    m.send(D[zoe.label], ME, L(2026, 3, 3, 16, 5), "نلتقي عند الجسر", 3, tag="right to left")
    m.send(D[zoe.label], ME, L(2026, 3, 3, 16, 6), "駅で会おう", 1, tag="Japanese")
    m.send(D[zoe.label], ME, L(2026, 3, 3, 16, 7), "NSString + NSObject", 2, tag="looks like an archive")
    m.send(D[zoe.label], ME, L(2026, 3, 3, 16, 8), "family 👨‍👩‍👧 flag 🇳🇴", 2, ("👨‍👩‍👧", "🇳🇴"), tag="joined emoji")

    # The same phrase in both kinds of chat
    for i in range(25):
        convo = D[nia.label] if i % 2 else lake
        m.send(convo, ME, m._free(convo, L(2026, 5, 1 + i, 17, 3)), "purple otter parade", tag="phrase")

    # -- people who do not count ------------------------------------------------------------------------
    def lone(p, fate, senders, year=2026, service="SMS", text="your table is ready"):
        c = m.direct(p, fate)
        for i, who in enumerate(senders):
            m.send(c, who, L(year, 1 + i % 6, 3 + i % 9, 11, i % 60, 30), text, service=service, tag=fate)
        return c

    lone(pizza, "one_sided", [pizza] * 45)
    lone(quinn, "one_sided", [ME] * 12, year=2025)
    lone(Person("short code", ["12345"], False), "unnamed", [Person("x", ["12345"], False)] * 30, text="your code is ready")
    chatty = Person("two-way short code", ["554321"], False)
    lone(chatty, "unnamed", [ME, chatty] * 6, text="reply stop to stop")
    shop = Person("business", ["urn:biz:00000000-0000-4000-8000-000000000001"], False)
    lone(shop, "unnamed", [ME, shop, shop] * 4, service="iMessage", text="how can we help")
    bank = Person("letters", ["ACMEBANK"], False)
    lone(bank, "unnamed", [bank] * 8, text="statement available")
    few = s("+13125550150")
    lone(few, "unnamed", [few] * 9 + [ME] * 2)
    lop = s("+13125550151")
    lone(lop, "unnamed", [lop] * 97 + [ME] * 3)
    for n in range(160, 166):
        stranger = s("+1312555%04d" % n)
        lone(stranger, "unnamed", [stranger], year=2025, text="hello is this the owner")

    # -- unsaved, but real conversations ---------------------------------------------------------------
    twin_a, twin_b, pal = s("+12025550142"), s("+13125550142"), s("pal@example.net")
    ca, cb, cp = m.direct(twin_a), m.direct(twin_b), m.direct(pal)
    for i in range(22):
        m.send(ca, (ME, twin_a)[i % 2], L(2026, 4, 1 + i, 13, 0), "about the bicycle", tag="unsaved number",
               **(dict(service="SMS", via="2025550142") if i < 11 else {}))                 # one person, two chats
    for i in range(14):
        m.send(cb, (ME, twin_b)[i % 2], L(2026, 4, 1 + i, 14, 0), "about the piano", service="SMS", tag="unsaved number")
    for i in range(6):
        m.send(cp, (ME, pal)[i % 2], L(2025, 6, 1 + i, 14, 0), "notes from class", tag="unsaved email")

    # -- texting yourself ---------------------------------------------------------------------------------
    myself = m.direct(Person("me", [m.me_phone], True), "self_chat")
    for i in range(10):
        at = L(2026, 3, 1 + i, 8, 0)
        m.send(myself, ME, at, "note to self", tag="self chat")
        m.send(myself, myself.person, at + timedelta(seconds=1), "note to self", tag="self chat")
        m.send(myself, ME, at + timedelta(minutes=9), "note to self", via=m.me_email, tag="self chat by email")

    # A row that belongs to no chat (deleted conversations leave these behind)
    for i in range(4):
        m.send(None, ME, L(2025, 5, 5, 5, i), "left behind", fate="orphan", tag="no chat")

    # Now and then a row names a friend's number as the receiving line; that does not make it yours
    for row in [m._messages[r.id - 1] for r in m.rows if r.convo is D[ben.label]][:6]:
        row["destination_caller_id"] = ben.handles[0]
    m._messages[next(r.id for r in m.rows if r.convo is D[ben.label] and r.local.year == 2024) - 1]["service"] = None

    m.check()
    return m


def odd_rows(m, convo, friend, second_chat):
    """Every row type that must not be counted, next to look-alikes that must be."""
    L, group = m.local, convo.kind == "group"
    clock = [L(2026, 5, 11, 9, 0) if group else L(2026, 5, 12, 9, 0)]
    target = "p:0/" + "0" * 8 + "-0000-4000-8000-" + "0" * 12

    def at(minutes=6):
        clock[0] = m._free(convo, clock[0] + timedelta(minutes=minutes))
        return clock[0]

    def add(sender, text, words=None, emojis=(), **kw):
        return m.send(convo, sender, at(), text, words, emojis, **kw)

    # Tapbacks and their removals, sticker tapbacks, emoji tapbacks
    if m.macos != "ancient":
        verbs = ["Loved", "Liked", "Disliked", "Laughed at", "Emphasized", "Questioned", "Reacted 🔥 to", "Reacted with a sticker to"]
        for i, verb in enumerate(verbs):
            for kind, who in ((2000 + i, friend), (3000 + i, ME)):
                add(who, "%s “see you there”" % verb, 0, associated_message_type=kind, associated_message_guid=target,
                    fate="reaction", tag="tapback %d" % kind)
        for kind in (2, 3, 1000):
            add(friend, OBJ, 0, associated_message_type=kind, associated_message_guid=target, attachments=1,
                balloon_bundle_id=None if kind == 1000 else "com.apple.messages.MSMessageExtensionBalloonPlugin:0:game",
                fate="sticker_or_app_update", tag="sticker or app update %d" % kind)

    # Tapbacks that arrive as plain text
    for i, text in enumerate(("Liked “see you there”", "Loved “ok”", "Laughed at “that soup was excellent”", "Emphasized “tent or cabin?”",
                              "Disliked “see you there”", "Questioned “ok”", "Reacted 😍 to “see you there”",
                              "Removed a heart from “ok”", 'Liked "see you there"',
                              "\u200a\u200b👍\u200b to \u200a“ok”\u200b")):
        add(friend, text, 0, service="RCS" if i % 2 else "SMS", how=("blob", "text")[i % 2], fate="reaction", tag="plain-text tapback")
    for text in ("Liked it a lot", "Loved that movie", "Questioned everything today", "Reacted badly to the news", "Removed the old tires"):
        add(ME, text, tag="not a tapback")

    # Things that happen to a chat
    for kind, action, title in ((1, 0, None), (1, 1, None), (2, 0, "Summer Trip"), (2, 0, "Lake House"), (3, 0, None), (3, 1, None),
                                (4, 0, None), (5, 0, None), (6, 0, None)):
        add(friend, None, 0, how="none", item_type=kind, group_action_type=action, group_title=title,
            fate="event", tag="chat event %d" % kind)

    # Unsent and edited
    if m.macos == "modern":
        edited = int((L(2026, 5, 12, 9, 0).timestamp() - COCOA_EPOCH) * 1e9)
        add(friend, None, 0, how="none", date_edited=edited, message_summary_info=UNSENT, fate="unsent", tag="unsent")
        add(ME, None, 0, how="none", date_edited=edited, message_summary_info=UNSENT, fate="unsent", tag="unsent")
        for who in (friend, ME):                                    # some of them have no date_edited
            add(who, None, 0, how="none", message_summary_info=UNSENT, fate="unsent", tag="unsent, without a date")
        add(ME, "edited and still one message", date_edited=edited, message_summary_info=EDITED, tag="edited")
        # Scheduled: waiting (in the future, or overdue because the Mac was off) and already sent
        m.send(convo, ME, m.now + timedelta(days=2), "send this later", schedule_type=2, schedule_state=1, is_sent=0,
               fate="scheduled", tag="scheduled, waiting")
        add(ME, "send this later too", schedule_type=2, schedule_state=1, is_sent=0, fate="scheduled", tag="scheduled, overdue")
        add(ME, "sent on schedule", schedule_type=2, schedule_state=3, tag="scheduled, sent")
    add(friend, None, 0, how="none", fate="empty", tag="no text, no attachment")
    # It was sent, but the database has lost the words
    add(ME, None, 0, how="none", message_summary_info=plistlib.dumps({"ust": True}, fmt=plistlib.FMT_BINARY), tag="text lost")
    add(ME, None, 0, how="none", tag="text lost")
    m.send(convo, friend, m.now + timedelta(hours=30), "from tomorrow", fate="future", tag="dated in the future")
    m.send(convo, friend, m.now + timedelta(days=2000), "from the next decade", fate="future", tag="dated in the future")

    # Attachments with and without text
    add(friend, OBJ, 0, attachments=1, tag="photo")
    add(ME, OBJ + OBJ, 0, attachments=2, tag="two photos")
    add(ME, OBJ + "sunset from the pier", 4, attachments=1, tag="photo with text")
    add(friend, None, 0, how="none", attachments=1, tag="attachment row with no text at all")
    add(ME, None, 0, how="none", attachments=1, tag="attachment row with no text at all")
    add(ME, "could not be delivered", error=22, is_sent=0, is_delivered=0, fate="not_sent", tag="failed to send")
    add(ME, "could not be delivered", tag="failed to send, sent again")
    add(ME, "went out in the end", error=22, is_sent=1, tag="sent with an error code")

    # One message in two chats
    add(friend, "one row in two chats", also_in=[second_chat], tag="double join")
    add(ME, "sent row in two chats", also_in=[second_chat], tag="double join")

    # Re-sent over another service: the same words again, seconds or minutes later
    def pair(sender, text, first, second, gap, again="duplicate", tag="re-sent over another service", second_sender=False, **kw):
        t = at(8)
        one = m.send(convo, sender, t, text, service=first, tag=tag, **kw)
        m.send(convo, sender if second_sender is False else second_sender, t + timedelta(seconds=gap), text, service=second,
               fate=again, tag=tag + " (second)", same_as=one.id if again == "duplicate" else None, **kw)

    pair(ME, "did this go through", "iMessage", "SMS", 4)
    pair(friend, "testing the new phone", "iMessage", "RCS", 9)
    pair(ME, "green bubble time", "RCS", "SMS", 30)
    pair(friend, "the ferry is delayed", "iMessage", "SMS", 300, tag="fallback after five minutes")
    pair(friend, "saved you a seat", "iMessage", "SMS", 3540, tag="fallback after an hour")
    pair(friend, "who left the gate open", "SMS", "iMessage", 90)
    pair(friend, "is the gate still open", "SMS", "iMessage", 150, again=COUNTED, tag="asked again on iMessage")
    pair(ME, "yes yes", "iMessage", "iMessage", 5, again=COUNTED, tag="said twice")
    pair(ME, "are you home", "iMessage", "SMS", 3600, again=COUNTED, tag="asked again an hour later")
    pair(ME, "same words from both sides", "iMessage", "SMS", 6, again=COUNTED, tag="both said it", second_sender=friend)
    # Said, sent again as SMS, and said once more: two messages
    t = at(8)
    one = m.send(convo, ME, t, "ok then", tag="said again after a re-send")
    m.send(convo, ME, t + timedelta(seconds=4), "ok then", service="SMS", fate="duplicate", same_as=one.id, tag="said again after a re-send (second)")
    m.send(convo, ME, t + timedelta(seconds=60), "ok then", tag="said again after a re-send")
    if group:
        other = next(p for p in convo.members if p is not friend and p.saved)
        pair(friend, "me too", "iMessage", "SMS", 5, again=COUNTED, tag="two members said it", second_sender=other)


# --------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------

def main(argv=None):
    p = argparse.ArgumentParser(description="Write an invented Messages history (and its right answers) for testing or a demo.")
    p.add_argument("folder", help="where to write it; used as the home folder of the fake Mac")
    p.add_argument("--timezone", default="America/Chicago", help="the fake Mac's time zone (default: %(default)s)")
    p.add_argument("--macos", choices=sorted(MISSING_ON), default="modern", help="which generation of the database to imitate")
    p.add_argument("--seed", type=int, default=2026)
    a = p.parse_args(argv)
    mac = demo(a.timezone, a.macos, a.seed)
    paths = mac.write(a.folder)
    answers = {"all": mac.expected()}
    answers.update({y: mac.expected(int(y)) for y in answers["all"]["years"]})
    for v in answers.values():
        v.pop("ids")
    out = paths["home"] / "expected.json"
    out.write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Wrote %d message rows, of which %d count." % (len(mac.rows), answers["all"]["total"]))
    print("Right answers: %s" % out)
    print("\nMake the report from it:")
    print("  WRAPPED_DB='%s' \\\n  WRAPPED_ADDRESSBOOK='%s' \\\n  WRAPPED_TIMEZONE='%s' WRAPPED_NOW='%s' \\\n  WRAPPED_OUTPUT_DIR='%s' \\\n  '%s' '%s'"
          % (paths["db"].resolve(), paths["address_book"].resolve(), a.timezone, mac.now.isoformat(), (paths["home"] / "output").resolve(),
             sys.executable, Path(__file__).resolve().parent.parent / "main.py"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
