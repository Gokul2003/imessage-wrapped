"""Extract messages and conversations from chat.db (opened read-only).

One row of `message` counts once. Rows that are not messages (tapbacks, stickers, group renames,
unsent drafts...) and repeats are dropped, each with a reason, so the totals can be explained.
"""
import re
import sqlite3
from collections import namedtuple

import pandas as pd

import config
from config import OWN_HANDLE_MIN_SHARE, TIMEZONE, WrappedError
from contacts import index_contacts, normalize_handle, resolve_contact_key
from database import connect_db, table_columns

# Apple's Cocoa epoch: 2001-01-01 00:00:00 UTC
COCOA_EPOCH_OFFSET = 978307200

# Object replacement character Apple uses as an inline attachment placeholder
ATTACHMENT_CHAR = '\ufffc'

# Tapback reactions sent as plain text by Android / SMS / RCS clients: 'Liked “...”', 'Loved an image'.
# The quote (or picture) has to be all there is: 'Loved “Titanic” so much' is a normal message.
PLAINTEXT_REACTION_RE = re.compile(
    r'(?:Liked|Loved|Laughed at|Emphasized|Disliked|Questioned|Reacted [^a-zA-Z\s]{1,16} to|Removed an? .{1,40}? from)'
    r' (?:[“"].*[”"]|an? (?:image|photo|picture|movie|video|gif|sticker|attachment|audio message|voice message'
    r'|link|file|location|contact))\s*',
    re.DOTALL
)

# Same text, same direction, same conversation, different service within this window = fallback re-send
CROSS_SERVICE_DUP_SECONDS = 120

DIRECT_STYLE, GROUP_STYLE = 45, 43

# A group conversation: its name (None if nobody named it) and the handles of the others in it
Group = namedtuple('Group', 'display_name members')


# ---------------------------------------------------------------- conversations

def get_own_handles_from_db(min_share=OWN_HANDLE_MIN_SHARE):
    """Handles this Mac sends/receives as (destination_caller_id / account).

    Only handles used on at least `min_share` of all messages count, so a contact's number that
    shows up as destination_caller_id a couple of times is not mistaken for one of ours.
    """
    counts = {}
    conn = connect_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM message").fetchone()[0] or 1
        for column in sorted({'destination_caller_id', 'account'} & table_columns(conn, 'message')):
            for h, n in conn.execute(f"SELECT {column}, COUNT(*) FROM message GROUP BY 1"):
                key = normalize_handle(h)
                if key:
                    counts[key] = counts.get(key, 0) + n
    finally:
        conn.close()
    return {h for h, n in counts.items() if n / total >= min_share}


def _load_chats(conn, own):
    """One dict per row of `chat`: chat_id, is_group, chat_key, contact_id, display_name, members.

    Rows of one conversation share a chat_key. Direct chats: the other person's handle. Groups:
    chat rows with the same group_id, or with the same participants and the same name (Messages
    keeps separate rows for iMessage, SMS and RCS).
    """
    have = table_columns(conn, 'chat')
    pick = [c if c in have else 'NULL' for c in ('style', 'chat_identifier', 'display_name', 'group_id', 'guid')]
    participants = {}
    for chat_id, handle in conn.execute(
            "SELECT j.chat_id, h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id ORDER BY 1, 2"):
        participants.setdefault(chat_id, {}).setdefault(normalize_handle(handle), handle)

    rows, root = [], {}         # root: group chat -> an earlier chat row of the same group (union-find)
    first_with = {}             # something that identifies a group -> the first chat row that has it

    def find(chat_id):
        while root[chat_id] != chat_id:
            chat_id = root[chat_id]
        return chat_id

    for chat_id, style, identifier, name, group_id, guid in conn.execute(
            f"SELECT ROWID, {', '.join(pick)} FROM chat ORDER BY ROWID"):
        people = participants.get(chat_id, {})
        name = (name or '').strip() or None
        row = {'chat_id': chat_id, 'is_group': style == GROUP_STYLE or (style != DIRECT_STYLE and len(people) > 1),
               'display_name': name, 'members': {k: h for k, h in people.items() if k not in own}}
        if row['is_group']:
            row.update(contact_id=None, ref=group_id or guid or chat_id)
            root[chat_id] = chat_id
            for same in (group_id, row['members'] and (frozenset(row['members']), name)):
                if same:
                    first, last = sorted((find(first_with.setdefault(same, chat_id)), find(chat_id)))
                    root[last] = first
        else:
            handle = identifier or next(iter(people.values()), None)
            row.update(contact_id=handle, chat_key=f"direct:{normalize_handle(handle)}")
        rows.append(row)
    refs = {r['chat_id']: r['ref'] for r in rows if r['is_group']}
    for r in rows:
        if r['is_group']:
            r['chat_key'] = f"group:{refs[find(r['chat_id'])]}"
    return rows


def get_groups(exclude_handles=None):
    """{chat_key: Group} for every group conversation. `exclude_handles` are your own handles."""
    conn = connect_db()
    try:
        chats = _load_chats(conn, _own_handles(exclude_handles))
    finally:
        conn.close()
    groups = {}
    for c in chats:
        if c['is_group']:
            known = groups.get(c['chat_key'], Group(None, {}))
            # The newest chat row that has a name has the current one
            groups[c['chat_key']] = Group(c['display_name'] or known.display_name, {**known.members, **c['members']})
    return {key: Group(g.display_name, tuple(g.members.values())) for key, g in groups.items()}


def _own_handles(handles):
    return {normalize_handle(h) for h in handles or () if h}


# ---------------------------------------------------------------- messages

def _message_query(conn, now_ts):
    """SQL for every row of `message`, with a `reason` for those that are not messages.

    Optional columns are replaced by a neutral value where an older macOS does not have them.
    """
    have = table_columns(conn, 'message')

    def col(name, default='0'):
        return f"COALESCE(m.{name}, {default})" if name in have else default

    body = 'm.attributedBody' if 'attributedBody' in have else 'NULL'
    service = 'COALESCE(m.service, h.service)' if 'service' in have else 'h.service'
    # Nanoseconds since 2001 on modern macOS, whole seconds in very old rows
    unix_ms = (f"(CASE WHEN ABS(m.date) < 100000000000 THEN m.date * 1000 ELSE m.date / 1000000 END"
               f" + {COCOA_EPOCH_OFFSET * 1000})")
    return f"""
    SELECT m.ROWID AS message_id, j.chat_id, m.is_from_me, h.id AS sender, {service} AS service,
           {unix_ms} AS unix_ms, m.text,
           -- the encoded text is only needed where the plain one is blank
           CASE WHEN TRIM(COALESCE(m.text, ''), char(9, 10, 13, 32)) = '' THEN {body} END AS body,
           {col('cache_has_attachments')} AS has_attachment,
           CASE
             WHEN {col('item_type')} <> 0 THEN 'system_event'       -- joined, left, renamed, shared location
             WHEN {col('associated_message_type')} BETWEEN 2000 AND 3999 THEN 'reaction'
             WHEN {col('associated_message_type')} <> 0 THEN 'sticker_or_app_update'
             WHEN COALESCE(m.text, '') = '' AND {body} IS NULL AND {col('cache_has_attachments')} = 0 THEN 'empty'
             WHEN COALESCE(m.date, 0) = 0 THEN 'no_date'
             WHEN {col('schedule_type')} = 2 AND {col('schedule_state')} <> 3 THEN 'scheduled'  -- 3 = sent
             WHEN {unix_ms} > {int(now_ts * 1000)} THEN 'future'
             WHEN j.chat_id IS NULL THEN 'no_chat'                  -- deleted, or never filed in a chat
           END AS reason
    FROM message m
    LEFT JOIN chat_message_join j ON j.message_id = m.ROWID
    LEFT JOIN handle h ON h.ROWID = m.handle_id
    ORDER BY m.date, m.ROWID, j.chat_id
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


def _cross_service_repeats(df):
    """Ids of messages that repeat the one before (same conversation, sender and text) on another
    service within CROSS_SERVICE_DUP_SECONDS: an iMessage that was sent again as SMS or RCS."""
    same = ['chat_key', 'is_from_me', 'who', 'text_clean']
    s = df[(df['text_clean'] != '') & df['service'].notna()]
    s = s.assign(who=s['contact_id'].fillna(''))
    s = s[s.duplicated(same, keep=False)].sort_values(same + ['unix_ms'], kind='stable')
    before = s.shift()
    repeat = (s[same] == before[same]).all(axis=1) & (s['service'] != before['service']) \
        & (s['unix_ms'] - before['unix_ms'] <= CROSS_SERVICE_DUP_SECONDS * 1000)
    return s.loc[repeat, 'message_id']


def extract_messages(exclude_handles=None, return_dropped=False):
    """Every message, direct and group, one row each.

    Columns: message_id, is_group, chat_key (stable id of the conversation), contact_id (direct: the
    other person's handle; group: the sender's handle, None for your own messages), is_from_me, text,
    text_clean (without attachment placeholders), is_attachment_only, service, timestamp, datetime,
    year, month, day_of_week, hour, date.

    exclude_handles: your own handles; direct chats with them (texting yourself) are dropped.
    return_dropped: also return a DataFrame [message_id, year, reason, is_group] of the dropped rows.
    """
    own = _own_handles(exclude_handles)
    conn = connect_db()
    try:
        chats = {c['chat_id']: c for c in _load_chats(conn, own)}
        df = pd.read_sql_query(_message_query(conn, config.now().timestamp()), conn)
    except (sqlite3.Error, pd.errors.DatabaseError) as e:
        raise WrappedError(f"{config.CHAT_DB_PATH} could not be read ({e}).")
    finally:
        conn.close()
    if df.empty:
        raise WrappedError(f"The Messages database at {config.CHAT_DB_PATH} is empty. Open the Messages app, "
                           "let it load your conversations, then try again.")
    print(f"Rows in the database: {df['message_id'].nunique():,}")

    for column in ('is_group', 'chat_key', 'contact_id'):
        df[column] = df['chat_id'].map({i: c[column] for i, c in chats.items()})
    df['is_group'] = df['is_group'].eq(True)
    df.loc[df['chat_key'].isna() & df['reason'].isna(), 'reason'] = 'no_chat'
    dropped = []

    def drop(mask, reason):
        nonlocal df
        mask = mask.fillna(False).astype(bool)
        if mask.any():
            dropped.append(df.loc[mask, ['message_id', 'unix_ms', 'is_group']].assign(reason=reason))
            df = df[~mask].copy()

    # A message joined to two chats comes back twice
    drop(df.duplicated('message_id', keep='first'), 'duplicate')
    drop(df['reason'].notna(), df['reason'])
    df = df.drop(columns=['reason', 'chat_id'])

    # Attachment-only, Handwriting and Digital Touch rows still count; their text_clean is empty
    texts = [_message_text(t, b) for t, b in zip(df['text'], df.pop('body'))]
    df['text'] = pd.Series(texts, index=df.index, dtype=object)
    df['text_clean'] = df['text'].str.replace(ATTACHMENT_CHAR, '', regex=False).str.strip()
    df['is_attachment_only'] = (df['text_clean'] == '') & (
        df['text'].str.contains(ATTACHMENT_CHAR, regex=False) | (df.pop('has_attachment') != 0))
    drop(df['text_clean'].str.fullmatch(PLAINTEXT_REACTION_RE), 'reaction')

    # Direct chats already have the other person's handle; in groups it is the sender's
    sender = df.pop('sender')
    df['contact_id'] = df['contact_id'].where(~df['is_group'], sender.where(df['is_from_me'] == 0))

    if own:
        mine = dict.fromkeys(own, 'me')
        index = index_contacts(mine)
        direct_ids = df.loc[~df['is_group'], 'contact_id'].dropna().unique()
        self_chats = {h for h in direct_ids if resolve_contact_key(normalize_handle(h), mine, index)}
        drop(~df['is_group'] & df['contact_id'].isin(self_chats), 'self_chat')

    drop(df['message_id'].isin(_cross_service_repeats(df)), 'duplicate')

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
