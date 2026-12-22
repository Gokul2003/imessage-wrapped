"""Extract messages and conversations from chat.db (opened read-only).

One row of `message` counts once. Rows that are not messages (tapbacks, stickers, group renames,
unsent messages...) and second copies are dropped, each with one reason, so counted and dropped rows
add up to the whole table.
"""
import plistlib
import re
import sqlite3
from collections import namedtuple

import pandas as pd

import config
from config import OWN_HANDLE_MIN_SHARE, TIMEZONE, WrappedError
from contacts import index_contacts, normalize_handle, resolve_contact_key
from database import EMPTY_DATABASE_HELP, connect_db, table_columns

# Apple's Cocoa epoch: 2001-01-01 00:00:00 UTC
COCOA_EPOCH_OFFSET = 978307200

# Object replacement character Apple uses as an inline attachment placeholder
ATTACHMENT_CHAR = '\ufffc'

# Tapback reactions sent as plain text by Android / SMS / RCS clients: 'Liked “...”', 'Loved an image',
# and '👍 to “...”' from Google Messages, which puts invisible spaces around the parts.
# The quote (or picture) has to be all there is: 'Loved “Titanic” so much' is a normal message.
INVISIBLE_RE = re.compile('[\u200a-\u200f\u202a-\u202e\u2060-\u2064\ufeff]')
PLAINTEXT_REACTION_RE = re.compile(
    r'\s*(?:'
    r'(?:Liked|Loved|Laughed at|Emphasized|Disliked|Questioned|Reacted (?:with )?[^a-zA-Z\s]{1,16} to'
    r'|Removed an? .{1,40}? from)'
    r' (?:[“"].*[”"]|(?:an?|\d+) (?:image|photo|picture|movie|video|gif|sticker|attachment|audio message|voice message'
    r'|link|file|location|contact|contact card)s?)'
    r'|(?:[0-9#*]\ufe0f?\u20e3|[^\w\s\x00-\x7f“”]{1,16}) to [“"].*[”"]'
    r')\s*',
    re.DOTALL
)

# The same text from the same person in the same conversation on another service is a second copy:
# when a message does not arrive, the phone sends it again by RCS or SMS, up to an hour later. In
# the other direction there is no such mechanism, only copies that arrive together.
FALLBACK_SECONDS = 3600
CROSS_SERVICE_DUP_SECONDS = 120
SERVICE_RANK = {'imessage': 2, 'imessagelite': 2, 'rcs': 1}  # anything else (SMS) is the last resort: 0

DIRECT_STYLE, GROUP_STYLE = 45, 43

# A group conversation: its name (None if nobody named it) and the handles of the others in it
Group = namedtuple('Group', 'display_name members')


# ---------------------------------------------------------------- conversations

def get_own_handles_from_db(min_share=OWN_HANDLE_MIN_SHARE):
    """Phone numbers and emails this Mac sends and receives as (destination_caller_id and account).

    Now and then a row names a friend's number as the receiving one. So a handle must be used on at
    least `min_share` of all messages, and more often than messages arrive from it.
    """
    used, spelling = {}, {}
    conn = connect_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM message").fetchone()[0] or 1
        for column in sorted({'destination_caller_id', 'account'} & table_columns(conn, 'message')):
            for h, n in conn.execute(f"SELECT {column}, COUNT(*) FROM message GROUP BY 1"):
                key = normalize_handle(h)
                if key:
                    used[key] = used.get(key, 0) + n
                    spelling[key] = re.sub(r'^[ep]:', '', h, flags=re.I)
        for h, n in conn.execute("SELECT h.id, COUNT(*) FROM message m JOIN handle h ON h.ROWID = m.handle_id "
                                 "WHERE m.is_from_me = 0 GROUP BY 1"):
            if used.get(normalize_handle(h), n + 1) <= n:
                del used[normalize_handle(h)]
    finally:
        conn.close()
    return {spelling[h] for h, n in used.items() if n / total >= min_share}


def get_handles():
    """Every phone number, email and business address in the database, as it is written there."""
    conn = connect_db()
    try:
        handles = {h for h, in conn.execute("SELECT DISTINCT id FROM handle") if h}
        if 'chat_identifier' in table_columns(conn, 'chat'):
            handles |= {c['contact_id'] for c in _load_chats(conn, set(), {}) if c['contact_id']}
    finally:
        conn.close()
    return sorted(handles)


def _load_chats(conn, own, people):
    """One dict per row of `chat`: chat_id, is_group, chat_key, contact_id, display_name, members, newest.

    Rows of one conversation share a chat_key. Direct chats: the other person's handle. Groups:
    Messages keeps separate rows for iMessage, SMS and RCS. They are one group when they have the same
    group_id, or the same people and the same name. An SMS or RCS row without a name also belongs to
    the only named group with the same people, because just iMessage groups can be given a name.
    """
    have = table_columns(conn, 'chat')
    pick = [c if c in have else 'NULL' for c in (
        'style', 'chat_identifier', 'display_name', 'group_id', 'guid', 'service_name')]
    participants = {}
    for chat_id, handle in conn.execute(
            "SELECT j.chat_id, h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id ORDER BY 1, 2"):
        participants.setdefault(chat_id, {}).setdefault(normalize_handle(handle), handle)
    when = 'message_date' if 'message_date' in table_columns(conn, 'chat_message_join') else 'message_id'
    newest = dict(conn.execute(f"SELECT chat_id, MAX({when}) FROM chat_message_join GROUP BY 1"))

    rows, root = [], {}         # root: group chat -> an earlier chat row of the same group (union-find)
    first_with = {}             # something that identifies a group -> the first chat row that has it

    def find(chat_id):
        while root[chat_id] != chat_id:
            chat_id = root[chat_id]
        return chat_id

    def join(a, b):
        first, last = sorted((find(a), find(b)))
        root[last] = first

    for chat_id, style, identifier, name, group_id, guid, service in conn.execute(
            f"SELECT ROWID, {', '.join(pick)} FROM chat ORDER BY ROWID"):
        handles = participants.get(chat_id, {})
        name = (name or '').strip() or None
        row = {'chat_id': chat_id, 'is_group': style == GROUP_STYLE or (style != DIRECT_STYLE and len(handles) > 1),
               'display_name': name, 'members': {k: h for k, h in handles.items() if k not in own},
               'newest': newest.get(chat_id) or 0}
        if row['is_group']:
            who = frozenset(people.get(h, k) for k, h in row['members'].items())
            row.update(contact_id=None, ref=group_id or guid or chat_id, people=who, service=service)
            root[chat_id] = chat_id
            for same in (group_id, who and (who, name)):
                if same:
                    join(first_with.setdefault(same, chat_id), chat_id)
        else:
            handle = identifier or next(iter(handles.values()), None)
            row.update(contact_id=handle, chat_key=f"direct:{normalize_handle(handle)}")
        rows.append(row)

    groups = {}
    for r in rows:
        if r['is_group']:
            groups.setdefault(find(r['chat_id']), []).append(r)
    named = {}                  # people -> the groups with a name that have (had) exactly these people
    for first, members in groups.items():
        if any(r['display_name'] for r in members):
            for who in {r['people'] for r in members}:
                named.setdefault(who, set()).add(first)
    for first, members in groups.items():
        same = named.get(members[0]['people'], ())
        if members[0]['people'] and len(same) == 1 and not any(
                r['display_name'] or r['service'] not in ('SMS', 'RCS') for r in members):
            join(first, *same)

    refs = {r['chat_id']: r['ref'] for r in rows if r['is_group']}
    for r in rows:
        if r['is_group']:
            r['chat_key'] = f"group:{refs[find(r['chat_id'])]}"
    return rows


def get_groups(exclude_handles=None, people=None):
    """{chat_key: Group} for every group conversation. The arguments are those of extract_messages."""
    conn = connect_db()
    try:
        chats = _load_chats(conn, _normalized(exclude_handles), people or {})
    finally:
        conn.close()
    groups = {}
    for c in sorted((c for c in chats if c['is_group']), key=lambda c: (c['newest'], c['chat_id'])):
        known = groups.get(c['chat_key'], Group(None, {}))
        # A group that was renamed may have an old name in some rows: the one used last is right
        groups[c['chat_key']] = Group(c['display_name'] or known.display_name, {**known.members, **c['members']})
    return {key: Group(g.display_name, tuple(g.members.values())) for key, g in groups.items()}


def _normalized(handles):
    return {normalize_handle(h) for h in handles or () if h}


# ---------------------------------------------------------------- messages

def _was_unsent(summary):
    """1 when message_summary_info lists retracted parts ('rp'): the message was unsent."""
    try:
        return int('rp' in plistlib.loads(summary)) if summary else 0
    except Exception:  # not a property list
        return 0


def _message_query(conn, now_ts):
    """SQL for every row of `message`, with a `reason` for those that are not messages.

    Optional columns are replaced by a neutral value where an older macOS does not have them.
    A message in two chats comes back twice, the better chat first.
    """
    have = table_columns(conn, 'message')
    conn.create_function('was_unsent', 1, _was_unsent)

    def col(name, default='0'):
        return f"COALESCE(m.{name}, {default})" if name in have else default

    body = 'm.attributedBody' if 'attributedBody' in have else 'NULL'
    service = 'COALESCE(m.service, h.service)' if 'service' in have else 'h.service'
    summary = 'm.message_summary_info' if 'message_summary_info' in have else 'NULL'
    identifier = 'c.chat_identifier' if 'chat_identifier' in table_columns(conn, 'chat') else 'NULL'
    # Nanoseconds since 2001 on modern macOS, whole seconds in very old rows
    unix_ms = (f"(CASE WHEN ABS(m.date) < 100000000000 THEN m.date * 1000 ELSE m.date / 1000000 END"
               f" + {COCOA_EPOCH_OFFSET * 1000})")
    blank = f"COALESCE(m.text, '') = '' AND {body} IS NULL AND {col('cache_has_attachments')} = 0"
    return f"""
    SELECT m.ROWID AS message_id, c.ROWID AS chat_id, m.is_from_me, h.id AS sender, {service} AS service,
           {unix_ms} AS unix_ms, m.text,
           -- the encoded text is only needed where the plain one is blank
           CASE WHEN TRIM(COALESCE(m.text, ''), char(9, 10, 13, 32)) = '' THEN {body} END AS body,
           {col('cache_has_attachments')} AS has_attachment,
           CASE
             WHEN {col('item_type')} <> 0 THEN 'system_event'       -- joined, left, renamed, shared location
             WHEN {col('associated_message_type')} BETWEEN 2000 AND 3999 THEN 'reaction'
             WHEN {col('associated_message_type')} <> 0 THEN 'sticker_or_app_update'
             WHEN {blank} AND ({col('date_edited')} > 0 OR {col('date_retracted')} > 0 OR was_unsent({summary}))
               THEN 'unsent'
             WHEN m.is_from_me = 1 AND {col('error')} <> 0 AND {col('is_sent', '1')} = 0 THEN 'not_sent'
             -- a blank message that did go out counts: the database has lost its text
             WHEN {blank} AND NOT (m.is_from_me = 1 AND {col('is_sent')} = 1) THEN 'empty'
             WHEN COALESCE(m.date, 0) = 0 THEN 'no_date'
             WHEN {col('schedule_type')} = 2 AND {col('schedule_state')} <> 3 THEN 'scheduled'  -- 3 = sent
             WHEN {unix_ms} > {int(now_ts * 1000)} THEN 'future'
             WHEN c.ROWID IS NULL THEN 'no_chat'                    -- deleted, or never filed in a chat
           END AS reason
    FROM message m
    LEFT JOIN chat_message_join j ON j.message_id = m.ROWID
    LEFT JOIN chat c ON c.ROWID = j.chat_id
    LEFT JOIN handle h ON h.ROWID = m.handle_id
    ORDER BY m.date, m.ROWID, c.ROWID IS NULL, COALESCE({identifier} = h.id, 0) DESC, c.ROWID
    """


def decode_attributed_body(blob):
    """Decode the plain string out of an NSAttributedString typedstream blob.

    Layout after the class name: b'NSString' <class-version bytes> b'+' <length> <utf-8 bytes>.
    The length is one byte, or 0x81 + uint16 LE, 0x82 + uint32 LE, 0x83 + uint64 LE.
    Returns None when the blob has no NSString payload.
    """
    if not blob:
        return None
    try:
        i = blob.find(b'NSString')
        if i < 0:
            return None
        j = blob.find(b'+', i + 8, i + 24)
        if j < 0:
            return None
        k = j + 1
        b0 = blob[k]
        if b0 == 0x81:
            n = int.from_bytes(blob[k + 1:k + 3], 'little'); k += 3
        elif b0 == 0x82:
            n = int.from_bytes(blob[k + 1:k + 5], 'little'); k += 5
        elif b0 == 0x83:
            n = int.from_bytes(blob[k + 1:k + 9], 'little'); k += 9
        else:
            n = b0; k += 1
        return bytes(blob[k:k + n]).decode('utf-8', errors='replace')
    except (IndexError, TypeError):
        return None


def _message_text(text, body):
    """The text column when it has something in it, else the decoded attributedBody, else ''."""
    if isinstance(text, str) and text.strip():
        return text
    return (decode_attributed_body(body) if isinstance(body, bytes) else None) or ''


def _local_time(unix_ms):
    return pd.to_datetime(unix_ms, unit='ms', utc=True).dt.tz_convert(TIMEZONE)


def _add_time_columns(df):
    df['timestamp'] = df['unix_ms'] / 1000
    df['datetime'] = _local_time(df.pop('unix_ms'))
    df['year'] = df['datetime'].dt.year
    df['month'] = df['datetime'].dt.month
    df['day_of_week'] = df['datetime'].dt.day_of_week
    df['hour'] = df['datetime'].dt.hour
    df['date'] = df['datetime'].dt.date
    return df


def _second_copies(df, people):
    """Ids of messages that are a copy of an earlier one (same conversation, sender and text) on
    another service, see FALLBACK_SECONDS. Everything is compared with the last message that is kept."""
    df = df[(df['text_clean'] != '') & df['service'].notna()]
    who = df['contact_id'].map(people).fillna(df['contact_id']).fillna('')
    # A person's chats by number and by email are one conversation
    df = df.assign(who=who, talk=df['chat_key'].where(df['is_group'] | (who == ''), 'direct:' + who),
                   rank=df['service'].str.lower().map(SERVICE_RANK).fillna(0))
    same = ['talk', 'is_from_me', 'who', 'text_clean']
    df = df[df.duplicated(same, keep=False)].sort_values(['unix_ms', 'message_id'])
    copies, kept = [], {}
    for *key, message_id, at, service, rank in df[same + ['message_id', 'unix_ms', 'service', 'rank']].itertuples(
            index=False, name=None):
        before = kept.get(tuple(key))
        if before and service != before[1]:
            window = FALLBACK_SECONDS if rank < before[2] else CROSS_SERVICE_DUP_SECONDS
            if at - before[0] < window * 1000:
                copies.append(message_id)
                continue
        kept[tuple(key)] = (at, service, rank)
    return copies


def extract_messages(exclude_handles=None, people=None, return_dropped=False):
    """Every message, direct and group, one row each.

    Columns: message_id, is_group, chat_key (stable id of the conversation), contact_id (direct: the
    other person's handle; group: the sender's handle, None for your own messages), is_from_me, text,
    text_clean (without attachment placeholders), is_attachment_only, service, timestamp, datetime,
    year, month, day_of_week, hour, date.

    exclude_handles: your own handles; direct chats with them (texting yourself) are dropped.
    people: {handle: person} from contacts.identify_people, to recognize one person with two handles.
    return_dropped: also return a DataFrame [message_id, year, reason, is_group] of the dropped rows.
    """
    own, people = _normalized(exclude_handles), people or {}
    conn = connect_db()
    try:
        chats = {c['chat_id']: c for c in _load_chats(conn, own, people)}
        df = pd.read_sql_query(_message_query(conn, config.now().timestamp()), conn)
    except (sqlite3.Error, pd.errors.DatabaseError) as e:
        raise WrappedError(f"{config.CHAT_DB_PATH} could not be read ({e}).")
    finally:
        conn.close()
    if df.empty:
        raise WrappedError(EMPTY_DATABASE_HELP)
    df = df.drop_duplicates('message_id')  # filed in two chats: still one message
    print(f"Rows in the database: {len(df):,}")

    for column in ('is_group', 'chat_key', 'contact_id'):
        df[column] = df['chat_id'].map({i: c[column] for i, c in chats.items()})
    df['is_group'] = df['is_group'].eq(True)
    dropped = []

    def drop(mask, reason):
        nonlocal df
        mask = mask.fillna(False).astype(bool)
        if mask.any():
            dropped.append(df.loc[mask, ['message_id', 'unix_ms', 'is_group']].assign(reason=reason))
            df = df[~mask].copy()

    drop(df['reason'].notna(), df['reason'])
    df = df.drop(columns=['reason', 'chat_id'])

    # Attachment-only, Handwriting and Digital Touch rows still count; their text_clean is empty
    texts = [_message_text(t, b) for t, b in zip(df['text'], df.pop('body'))]
    df['text'] = pd.Series(texts, index=df.index, dtype=object)
    df['text_clean'] = df['text'].str.replace(ATTACHMENT_CHAR, '', regex=False).str.strip()
    df['is_attachment_only'] = (df['text_clean'] == '') & (
        df['text'].str.contains(ATTACHMENT_CHAR, regex=False) | (df.pop('has_attachment') != 0))
    drop(df['text_clean'].str.replace(INVISIBLE_RE, '', regex=True).str.fullmatch(PLAINTEXT_REACTION_RE), 'reaction')

    # Direct chats already have the other person's handle; in groups it is the sender's
    sender = df.pop('sender')
    df['contact_id'] = df['contact_id'].where(~df['is_group'], sender.where(df['is_from_me'] == 0))

    if own:
        # One spelling per number, the one with a country code if there is one: it says more
        mine = {}
        for handle in sorted(h for h in exclude_handles if h):
            mine.setdefault(normalize_handle(handle), handle)
        mine = dict.fromkeys(mine.values(), 'me')
        index = index_contacts(mine)
        direct_ids = df.loc[~df['is_group'], 'contact_id'].dropna().unique()
        self_chats = {h for h in direct_ids if normalize_handle(h) in own or resolve_contact_key(h, mine, index)}
        drop(~df['is_group'] & df['contact_id'].isin(self_chats), 'self_chat')

    drop(df['message_id'].isin(_second_copies(df, people)), 'duplicate')

    if config.MIN_YEAR:
        drop(_local_time(df['unix_ms']).dt.year < config.MIN_YEAR, 'before_min_year')
    df = _add_time_columns(df.reset_index(drop=True))

    n_text = int((df['text_clean'] != '').sum())
    print(f"Messages: {len(df):,} ({int((~df['is_group']).sum()):,} direct, {int(df['is_group'].sum()):,} group); "
          f"{n_text:,} with text, {int(df['is_attachment_only'].sum()):,} attachment only")
    if not return_dropped:
        return df

    log = pd.concat(dropped or [df.head(0).assign(unix_ms=0, reason=None)], ignore_index=True)
    log['year'] = _local_time(log['unix_ms']).dt.year
    return df, log[['message_id', 'year', 'reason', 'is_group']]
