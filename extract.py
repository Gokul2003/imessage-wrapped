"""Extract iMessage data from chat.db."""
import re
import sqlite3

import pandas as pd

from config import CHAT_DB_PATH, MIN_YEAR, TIMEZONE, OWN_HANDLE_MIN_SHARE

# Apple's Cocoa epoch: 2001-01-01 00:00:00 UTC
COCOA_EPOCH_OFFSET = 978307200

# Object replacement character Apple uses as an inline attachment placeholder
ATTACHMENT_CHAR = '\ufffc'

# Tapback reactions sent as plain text by Android / SMS / RCS clients, e.g. 'Liked "..."'
PLAINTEXT_REACTION_RE = re.compile(
    r'^(?:(?:Liked|Loved|Laughed at|Emphasized|Disliked|Questioned) [“"]'
    r'|Reacted .{1,8} to [“"]'
    r'|Removed (?:a|an) .+ from [“"])'
)

# Same text, same direction, same contact, different service within this window = fallback re-send
CROSS_SERVICE_DUP_SECONDS = 120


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


# Backwards-compatible name for the old (broken) heuristic decoder
extract_text_from_attributed_body = decode_attributed_body


def connect_db():
    """Connect to iMessage database (read-only)."""
    return sqlite3.connect(f"file:{CHAT_DB_PATH}?mode=ro", uri=True)


def normalize_handle(handle):
    """Normalize a handle/chat_identifier for comparison: strip e:/p: prefixes, lowercase emails,
    reduce phone numbers to their last 10 digits."""
    if handle is None:
        return ''
    h = re.sub(r'^[ep]:', '', str(handle).strip(), flags=re.I).strip().lower()
    if '@' in h:
        return h
    digits = re.sub(r'\D', '', h)
    if len(digits) == 11 and digits.startswith('1'):
        digits = digits[1:]
    return digits or h


def get_own_handles_from_db(min_share=OWN_HANDLE_MIN_SHARE):
    """Handles this Mac sends/receives as (destination_caller_id / account).

    Only handles used on at least `min_share` of all messages count, so a contact's number that
    shows up as destination_caller_id a couple of times is not mistaken for one of ours.
    """
    query = """
    SELECT h, SUM(n) FROM (
        SELECT destination_caller_id AS h, COUNT(*) AS n FROM message
         WHERE destination_caller_id IS NOT NULL AND destination_caller_id <> '' GROUP BY 1
        UNION ALL
        SELECT account AS h, COUNT(*) AS n FROM message
         WHERE account IS NOT NULL AND account <> '' GROUP BY 1
    ) GROUP BY h
    """
    with connect_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM message").fetchone()[0] or 1
        rows = conn.execute(query).fetchall()
    counts = {}
    for h, n in rows:
        key = normalize_handle(h)
        if key:
            counts[key] = counts.get(key, 0) + n
    return {h for h, n in counts.items() if n / total >= min_share}


def _add_time_columns(df):
    df['datetime'] = pd.to_datetime(df['timestamp'], unit='s', utc=True).dt.tz_convert(TIMEZONE)
    df['year'] = df['datetime'].dt.year
    df['month'] = df['datetime'].dt.month
    df['day_of_week'] = df['datetime'].dt.day_of_week
    df['hour'] = df['datetime'].dt.hour
    df['date'] = df['datetime'].dt.date
    return df


def get_excluded_message_log():
    """Messages the 1:1 query never admits, for the transparency footnote.

    Returns DataFrame [message_id, year, reason] with reason in
    {'group_chat', 'reaction', 'sticker_or_app_update'}.
    """
    query = """
    SELECT m.ROWID AS message_id,
           m.date / 1000000000 + ? AS timestamp,
           MIN(CASE
               WHEN c.style = 45 AND m.associated_message_type BETWEEN 2000 AND 3999 THEN 'reaction'
               WHEN c.style = 45 THEN 'sticker_or_app_update'
               ELSE 'group_chat'
           END) AS reason
    FROM message m
    JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
    JOIN chat c ON cmj.chat_id = c.ROWID
    WHERE (c.style = 45 AND COALESCE(m.associated_message_type, 0) <> 0)
       OR (c.style <> 45 AND COALESCE(m.associated_message_type, 0) = 0
           AND (m.text IS NOT NULL OR m.attributedBody IS NOT NULL))
    GROUP BY m.ROWID
    """
    with connect_db() as conn:
        log = pd.read_sql_query(query, conn, params=(COCOA_EPOCH_OFFSET,))
    log['year'] = pd.to_datetime(log['timestamp'], unit='s', utc=True).dt.tz_convert(TIMEZONE).dt.year
    return log[['message_id', 'year', 'reason']]


def extract_messages(exclude_handles=None, return_dropped=False):
    """Extract all 1:1 messages with metadata.

    exclude_handles: normalized handles whose 1:1 chats are dropped (your own handles / self-chat).
    return_dropped: also return a DataFrame [message_id, year, reason] of rows dropped here.
    """
    query = """
    SELECT
        m.ROWID as message_id,
        m.text,
        m.attributedBody,
        m.is_from_me,
        m.date / 1000000000 + ? as timestamp,
        m.date_read / 1000000000 + ? as timestamp_read,
        m.date_delivered / 1000000000 + ? as timestamp_delivered,
        h.id as handle_id,
        COALESCE(m.service, h.service) as service,  -- per-message service (iMessage/SMS/RCS)
        c.ROWID as chat_id,
        c.chat_identifier
    FROM message m
    JOIN chat_message_join cmj ON m.ROWID = cmj.message_id
    JOIN chat c ON cmj.chat_id = c.ROWID
    LEFT JOIN handle h ON m.handle_id = h.ROWID
    WHERE
        c.style = 45  -- 1:1 chats only (43 = group; many group IDs don't start with 'chat')
        AND COALESCE(m.associated_message_type, 0) = 0  -- skip tapbacks/reactions
        AND (m.text IS NOT NULL OR m.attributedBody IS NOT NULL)
    ORDER BY m.date
    """

    with connect_db() as conn:
        df = pd.read_sql_query(
            query,
            conn,
            params=(COCOA_EPOCH_OFFSET, COCOA_EPOCH_OFFSET, COCOA_EPOCH_OFFSET)
        )

    print(f"Raw messages fetched: {len(df):,}")
    dropped = []

    def drop(mask, reason):
        nonlocal df
        mask = mask.fillna(False).astype(bool)
        if mask.any():
            d = df.loc[mask, ['message_id', 'timestamp']].copy()
            d['reason'] = reason
            dropped.append(d)
        df = df[~mask]
        return int(mask.sum())

    # A message joined to two chats comes back twice
    n = drop(df.duplicated('message_id', keep='first'), 'duplicate')
    print(f"Duplicate chat joins removed: {n:,}")

    # Text: prefer the text column when it is a real non-empty string (SQL NULL arrives as float NaN,
    # which is truthy, so a plain truthiness check turned NULLs into the string 'nan'); otherwise
    # decode attributedBody.
    raw_text = df['text'].tolist()
    blobs = df['attributedBody'].tolist()
    texts = []
    for t, b in zip(raw_text, blobs):
        if isinstance(t, str) and t.strip():
            texts.append(t)
            continue
        decoded = decode_attributed_body(b) if isinstance(b, (bytes, bytearray, memoryview)) else None
        texts.append(decoded if decoded is not None else '')
    df = df.drop(columns=['attributedBody'])
    df['text'] = texts
    assert all(isinstance(t, str) for t in texts), "text decode regression: non-str text"
    n_nan = int((df['text'].str.lower() == 'nan').sum())
    assert n_nan <= max(50, len(df) // 1000), f"text decode regression: {n_nan:,} rows are the string 'nan'"

    # Content-analysis view of the text: attachment placeholders removed. Every row still counts
    # as a message (attachment-only, Handwriting and Digital Touch rows keep empty text_clean).
    df['text_clean'] = df['text'].str.replace(ATTACHMENT_CHAR, '', regex=False).str.strip()
    df['is_attachment_only'] = (df['text_clean'] == '') & df['text'].str.contains(ATTACHMENT_CHAR, regex=False)
    n_att = int(df['is_attachment_only'].sum())
    n_empty = int(((df['text_clean'] == '') & ~df['is_attachment_only']).sum())
    print(f"Messages with text: {len(df) - n_att - n_empty:,}  attachment-only: {n_att:,}  "
          f"no text (handwriting/Digital Touch/etc.): {n_empty:,}")

    # Plain-text tapbacks from non-Apple clients
    n = drop(df['text_clean'].str.match(PLAINTEXT_REACTION_RE), 'reaction')
    print(f"Plain-text reactions removed: {n:,}")

    # Contact key: the 1:1 chat's identifier (equals its single handle; sent rows often have no handle_id)
    df['contact_id'] = df['chat_identifier'].fillna(df['handle_id'])

    # Self-chat: 1:1 chats with your own phone/email
    if exclude_handles:
        own = {normalize_handle(h) for h in exclude_handles if h}
        n = drop(df['contact_id'].map(normalize_handle).isin(own), 'self_chat')
        print(f"Self-chat messages removed: {n:,}")

    # SMS <-> iMessage fallback re-sends: identical text, same contact and direction, different
    # service, within CROSS_SERVICE_DUP_SECONDS
    s = df.sort_values(['contact_id', 'is_from_me', 'text_clean', 'timestamp'])
    same = (
        (s['contact_id'] == s['contact_id'].shift())
        & (s['is_from_me'] == s['is_from_me'].shift())
        & (s['text_clean'] == s['text_clean'].shift())
        & (s['text_clean'] != '')
        & s['service'].notna() & s['service'].shift().notna()
        & (s['service'] != s['service'].shift())
        & ((s['timestamp'] - s['timestamp'].shift()).abs() <= CROSS_SERVICE_DUP_SECONDS)
    )
    n = drop(df['message_id'].isin(s.loc[same, 'message_id']), 'duplicate')
    print(f"Cross-service duplicate re-sends removed: {n:,}")

    df = _add_time_columns(df)
    if MIN_YEAR:
        n = drop(df['year'] < MIN_YEAR, 'before_min_year')
        if n:
            print(f"Dropped {n:,} messages before {MIN_YEAR}")

    print(f"Extracted {len(df):,} messages from {df['year'].min()} to {df['year'].max()}")
    print(f"Unique contacts: {df['contact_id'].nunique()}")

    df = df.reset_index(drop=True)
    if not return_dropped:
        return df

    if dropped:
        dropped_df = pd.concat(dropped, ignore_index=True)
        dropped_df['year'] = pd.to_datetime(dropped_df['timestamp'], unit='s', utc=True).dt.tz_convert(TIMEZONE).dt.year
        dropped_df = dropped_df[['message_id', 'year', 'reason']]
    else:
        dropped_df = pd.DataFrame(columns=['message_id', 'year', 'reason'])
    return df, dropped_df


if __name__ == "__main__":
    df = extract_messages()
    print(df.drop(columns=['text', 'text_clean']).head())
    print(f"\nMessages per year:")
    print(df.groupby('year').size())
