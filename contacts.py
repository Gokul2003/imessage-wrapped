"""Who is who: match phone numbers and emails to Contacts names, name the conversations, and decide
which conversations count."""
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import config
from config import (CONTACT_OVERRIDES_PATH, DATA_DIR, EXCLUDED_CONTACTS, MIN_TWO_WAY_RATIO,
                    SHORT_CODE_MAX_DIGITS, UNSAVED_MIN_EACH_WAY)
from database import open_readonly, table_columns

ADDRESSBOOK_DIR = Path.home() / "Library/Application Support/AddressBook"
CONTACTS_AUTHORIZED = 3  # CNAuthorizationStatusAuthorized

# A phone number or email inside a name. Not just any digits: "Trip 2024-2025" is a fine name.
_EMAIL_RE = re.compile(r'\S+@\S+\.\S+')
_NUMBER_RE = re.compile(r'\+\d(?:[\s().-]*\d){6,}|\d{9,}|\b\d{3}\)?[\s.-]*\d{3}[\s.-]\d{4}\b')


# ---------------------------------------------------------------- phone numbers

def normalize_phone(phone: str) -> str:
    """Digits of a phone number, without an extension, the 00 that dials abroad, or the leading 1 of
    US/Canada numbers. '' for anything that is not a phone number."""
    number = re.split(r'[,;#x]|ext', str(phone).lower())[0]
    if re.search(r'[^\W\d_]|@', number):
        return ''
    digits = ''.join(str(unicodedata.digit(c)) for c in number if c.isdigit())
    digits = digits[2:] if digits.startswith('00') else digits
    if len(digits) == 11 and digits.startswith('1'):
        digits = digits[1:]
    return digits


def normalize_handle(handle) -> str:
    """One spelling per phone number or email: e:/p: prefix removed, emails lowercased, phone
    numbers reduced to digits. Anything else (urn:biz:..., sender names) is only lowercased."""
    if handle is None or handle != handle:  # None / NaN
        return ''
    handle = re.sub(r'^[ep]:', '', str(handle).strip(), flags=re.I).strip().lower()
    return normalize_phone(handle) or handle


def _could_be_same_phone(a, b):
    """Whether two numbers with the same last digits may be one phone, written once with and once
    without its country code or leading 0 ('+44 7700 900123', '07700 900123')."""
    if len(normalize_phone(a).lstrip('0')) == len(normalize_phone(b).lstrip('0')):
        return False  # equally complete, so the digits that differ matter
    a, b = str(a).strip(), str(b).strip()
    return not (a.startswith('+') and b.startswith('+') and a[1:3] != b[1:3])  # different countries


def index_contacts(contacts_map: dict) -> dict:
    """Lookup table for resolve_contact_key: full number / email and last 9 and 8 digits -> keys."""
    index = {}
    for key in contacts_map:
        if '@' in key:
            index.setdefault(key.strip().lower(), []).append(key)
            continue
        digits = normalize_phone(key)
        if digits:
            index.setdefault(digits, []).append(key)
        for n in (9, 8):
            if len(digits) >= n:
                index.setdefault((n, digits[-n:]), []).append(key)
    return index


def resolve_contact_key(contact_id: str, contacts_map: dict, index: dict = None):
    """Return the contacts_map key that matches contact_id, or None.

    Numbers are compared by their digits. Without an exact match the last 9 (then 8) digits decide,
    but only if they point to one person. Pass index_contacts(contacts_map) when looking up many.
    """
    if not contact_id:
        return None
    if contact_id in contacts_map:
        return contact_id
    index = index_contacts(contacts_map) if index is None else index
    if '@' in contact_id:
        return next(iter(index.get(contact_id.strip().lower(), [])), None)
    digits = normalize_phone(contact_id)
    if digits and digits in index:
        return index[digits][0]
    for n in (9, 8):
        if len(digits) < n:
            continue
        found = [k for k in index.get((n, digits[-n:]), []) if _could_be_same_phone(k, contact_id)]
        if len({contacts_map[k] for k in found}) == 1:
            return found[0]
        if found:
            return None
    return None


def resolve_contact_id(contact_id: str, contacts_map: dict, index: dict = None) -> str:
    """Resolve a contact_id to a name (the contact_id itself when it is not in contacts_map)."""
    if not contact_id:
        return "Unknown"
    key = resolve_contact_key(contact_id, contacts_map, index)
    return contacts_map[key] if key is not None else contact_id


def is_phone_or_code(name):
    """True for names that are really a bare handle: numbers, short codes, emails."""
    name = '' if name is None else str(name).strip()
    if not name or name.lower() == 'unknown' or _EMAIL_RE.search(name) or name.startswith('+'):
        return True
    return sum(c.isdigit() for c in name) / len(name) > 0.5


# ---------------------------------------------------------------- the address book

@dataclass
class ContactBook:
    """Names from Contacts. `names` maps a phone number (as saved, spaces removed) or email to a name."""
    names: dict = field(default_factory=dict)
    card_ids: dict = field(default_factory=dict)     # same keys -> id of the card
    first_names: dict = field(default_factory=dict)  # name -> what to call the person for short
    own_handles: set = field(default_factory=set)    # numbers and emails on your own card
    source: str = None                               # where it came from; None = nothing readable
    _spelling: dict = field(default_factory=dict, repr=False)  # normalized handle -> its key in `names`

    def add(self, card_id, first, last, nickname, organization, phones, emails, is_me=False):
        first, last, nickname, organization = (
            (s or '').strip() for s in (first, last, nickname, organization))
        name = f"{first} {last}".strip() or nickname or organization
        keys = [re.sub(r'[^\d+,;#x]', '', p.lower()) for p in phones if p and normalize_phone(p)]
        keys += [e.strip().lower() for e in emails if e and e.strip()]
        if is_me:
            self.own_handles.update(keys)
        if not name:
            return
        self.first_names.setdefault(name, first or name)
        for key in keys:
            # A number that is on several cards, maybe written differently, goes to the last one
            old = self._spelling.get(normalize_handle(key))
            self.names.pop(old, None)
            self.card_ids.pop(old, None)
            self._spelling[normalize_handle(key)] = key
            self.names[key], self.card_ids[key] = name, card_id


def get_contacts_from_macos() -> ContactBook:
    """ContactBook from the Contacts framework; empty when it is missing or not allowed.

    Only used when access was already granted: asking from some apps (IDEs without a usage
    description) makes macOS kill the process, and the address book file needs no extra permission.
    """
    book = ContactBook()
    try:
        import Contacts as cn
    except ImportError:
        return book
    try:
        if cn.CNContactStore.authorizationStatusForEntityType_(cn.CNEntityTypeContacts) != CONTACTS_AUTHORIZED:
            return book
        store = cn.CNContactStore.alloc().init()
        keys = [cn.CNContactIdentifierKey, cn.CNContactGivenNameKey, cn.CNContactFamilyNameKey,
                cn.CNContactNicknameKey, cn.CNContactOrganizationNameKey, cn.CNContactPhoneNumbersKey,
                cn.CNContactEmailAddressesKey]

        def add(contact, is_me=False):
            book.add(str(contact.identifier()), contact.givenName(), contact.familyName(), contact.nickname(),
                     contact.organizationName(), [str(p.value().stringValue()) for p in contact.phoneNumbers()],
                     [str(e.value()) for e in contact.emailAddresses()], is_me)

        request = cn.CNContactFetchRequest.alloc().initWithKeysToFetch_(keys)
        store.enumerateContactsWithFetchRequest_error_usingBlock_(request, None, lambda contact, stop: add(contact))
        me, _ = store.unifiedMeContactWithKeysToFetch_error_(keys, None)
        if me is not None:
            add(me, is_me=True)
    except Exception as e:  # pyobjc raises its own error types
        print(f"The Contacts app could not be read ({e}).")
        return ContactBook()
    book.source = 'the Contacts app'
    return book


def get_contacts_from_addressbook() -> ContactBook:
    """ContactBook from the AddressBook databases (one per account). Needs only Full Disk Access."""
    book = ContactBook()
    where = Path(config.ADDRESSBOOK_PATH or ADDRESSBOOK_DIR)
    try:
        files = [where] if where.is_file() else sorted(where.rglob('*.abcddb'))
    except OSError:
        files = []
    for path in files:
        try:
            conn = open_readonly(path, 'ZABCDRECORD')
        except (sqlite3.Error, OSError):
            continue
        try:
            have = table_columns(conn, 'ZABCDRECORD')
            columns = ', '.join(c if c in have else 'NULL' for c in (
                'ZUNIQUEID', 'ZFIRSTNAME', 'ZLASTNAME', 'ZNICKNAME', 'ZORGANIZATION', 'ZCONTAINERWHERECONTACTISME'))
            handles = {}
            for kind, column, table in (('phones', 'ZFULLNUMBER', 'ZABCDPHONENUMBER'),
                                        ('emails', 'ZADDRESS', 'ZABCDEMAILADDRESS')):
                for owner, value in conn.execute(f"SELECT ZOWNER, {column} FROM {table} ORDER BY Z_PK"):
                    handles.setdefault(owner, {'phones': [], 'emails': []})[kind].append(value)
            for pk, card_id, first, last, nickname, organization, me in conn.execute(
                    f"SELECT Z_PK, {columns} FROM ZABCDRECORD ORDER BY Z_PK"):
                if pk in handles:
                    book.add(card_id or f"{path}:{pk}", first, last, nickname, organization,
                             is_me=me is not None, **handles[pk])
            book.source = 'the address book file'
        except sqlite3.Error as e:
            print(f"Skipped the address book {path} ({e}).")
        finally:
            conn.close()
    return book


def load_contacts() -> ContactBook:
    """Names from the Contacts app, or else from the address book file it keeps on disk."""
    book = ContactBook() if config.ADDRESSBOOK_PATH else get_contacts_from_macos()
    if not book.names:
        own = book.own_handles
        book = get_contacts_from_addressbook()
        book.own_handles |= own
    return book


def load_contact_overrides(path=CONTACT_OVERRIDES_PATH) -> dict:
    """Load the optional manual overrides file ({handle_or_name: display_name})."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        overrides = {str(k): str(v).strip() for k, v in data.items() if str(v).strip()}
        print(f"Loaded {len(overrides)} contact overrides from {path}")
        return overrides
    except (OSError, ValueError) as e:
        print(f"Ignoring contact overrides file {path}: {e}")
        return {}


def create_contact_mappings(handles, contacts_map: dict, overrides: dict = None) -> dict:
    """{handle: name} for every handle (an iterable, or a DataFrame with a contact_id column).

    Handles that are not in Contacts map to themselves. Overrides win over Contacts: a handle key
    sets the name for that handle; a key equal to a name renames every handle that resolved to it.
    """
    if isinstance(handles, pd.DataFrame):
        handles = handles['contact_id'].dropna().unique()
    overrides = overrides or {}
    index, override_index = index_contacts(contacts_map), index_contacts(overrides)
    mappings = {}
    for handle in map(str, handles):
        name = resolve_contact_id(handle, contacts_map, index)
        key = resolve_contact_key(handle, overrides, override_index) if overrides else None
        mappings[handle] = overrides[key] if key is not None else overrides.get(name, name)
    return mappings


def save_contact_mappings(mappings: dict):
    """Save contact mappings to JSON."""
    with open(DATA_DIR / "contacts.json", 'w', encoding='utf-8') as f:
        json.dump(mappings, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- conversations

def _can_be_a_person(handle):
    """False for short codes, businesses (urn:biz:..., RCS bots) and alphanumeric sender names."""
    handle = str(handle or '').lower()
    if '@' in handle:
        return not handle.endswith('rbm.goog')
    return len(normalize_phone(handle)) > SHORT_CODE_MAX_DIGITS


def _unsaved_labels(handles):
    """{chat_key: label} for unsaved people, most active first: 'Unsaved ·1234', 'Unsaved email'.
    People whose labels would be the same get a number."""
    labels, used = {}, {}
    for key, handle in handles.items():
        label = 'Unsaved email' if '@' in handle else f"Unsaved ·{normalize_phone(handle)[-4:]}"
        used[label] = used.get(label, 0) + 1
        labels[key] = label if used[label] == 1 else f"{label} ({used[label]})"
    return labels


def _group_label(group, people, first_names):
    """What to call a group, without ever showing a number or email.

    people: [(name or None, messages)], one entry per other person in the group.
    """
    name = group.display_name
    if name and not _EMAIL_RE.search(name) and not _NUMBER_RE.search(name):
        return name
    saved = [name for name, _ in sorted((p for p in people if p[0]), key=lambda p: (-p[1], p[0]))][:3]
    if not saved:
        return 'Unsaved group' + (f" · {len(people)} people" if len(people) > 1 else '')
    short = [first_names.get(name) or name.split()[0] for name in saved]
    if len(set(short)) < len(short):
        short = saved  # two of them share a first name
    more = len(people) - len(saved)
    return ', '.join(short) + (f" + {more} more" if more else '')


def _direct_chats(direct, saved):
    """Every direct chat (index: chat_key) with its name and the reason it does not count, if any."""
    chats = direct.groupby('chat_key').agg(
        handle=('contact_id', 'first'), total=('is_from_me', 'size'), sent=('is_from_me', 'sum'))
    chats = chats.sort_values('total', ascending=False, kind='stable')
    chats['name'] = chats['handle'].map(saved).astype(object)
    is_saved = chats['name'].notna()

    # One person can have several chats (phone and email): the two-way rule looks at all of them
    person = chats['name'].where(is_saved, chats.index)
    sums = chats.groupby(person)[['total', 'sent']].transform('sum')
    fewest = pd.concat([sums['sent'], sums['total'] - sums['sent']], axis=1).min(axis=1)
    two_way = fewest >= MIN_TWO_WAY_RATIO * sums['total']
    a_person = pd.Series([_can_be_a_person(h) for h in chats['handle']], index=chats.index, dtype=bool)
    real = ~is_saved & a_person & two_way & (fewest >= UNSAVED_MIN_EACH_WAY)

    for key, label in _unsaved_labels(chats.loc[real, 'handle']).items():
        chats.at[key, 'name'] = label
    chats['reason'] = None
    chats.loc[is_saved & ~two_way, 'reason'] = 'one_sided'
    chats.loc[~is_saved & ~real, 'reason'] = 'unnamed_contact'
    return chats


def _group_chats(in_groups, groups, saved, first_names):
    """Every group chat (index: chat_key) with name, named, members, and the reason it does not count."""
    received = in_groups[in_groups['is_from_me'] == 0]
    sent_by = {}
    for (key, handle), n in received.groupby(['chat_key', 'contact_id']).size().items():
        sent_by.setdefault(key, {})[handle] = int(n)
    rows = {}
    for key, you_wrote in in_groups.groupby('chat_key')['is_from_me'].max().items():
        group, senders = groups[key], sent_by.get(key, {})
        known = you_wrote or any(h in saved for h in (*group.members, *senders))
        messages = {}  # (name, or None and the handle) -> messages; one person can have several handles
        for handle in group.members or senders:
            who = (saved[handle], '') if handle in saved else (None, normalize_handle(handle))
            messages[who] = messages.get(who, 0) + senders.get(handle, 0)
        label = _group_label(group, [(name, n) for (name, _), n in messages.items()], first_names)
        rows[key] = (label, label == group.display_name, len(messages), None if known else 'unknown_group')
    return pd.DataFrame.from_dict(rows, orient='index', columns=['name', 'named', 'members', 'reason'], dtype=object)


def name_conversations(df, groups, mappings, first_names=None):
    """Name every conversation and keep the ones that count.

    df: from extract.extract_messages. groups: from extract.get_groups. mappings: {handle: name}.
    Adds contact_name (direct: the other person; group: who sent it, None for you and for people who
    are not in Contacts), group_name (None for direct), group_named (the group has a real name) and
    group_members (people in the group besides you, 0 for direct).

    Direct chats count when at least MIN_TWO_WAY_RATIO goes each way; an unsaved number or email also
    needs UNSAVED_MIN_EACH_WAY messages each way and must not be a short code or business. Groups
    count when you ever wrote in them or somebody in them is a saved contact.

    Returns (df, dropped) where dropped is a DataFrame [message_id, year, reason, is_group].
    """
    saved = {h: n for h, n in mappings.items() if n != h and not is_phone_or_code(n)}
    is_group, key = df['is_group'], df['chat_key']
    direct = _direct_chats(df[~is_group], saved)
    group = _group_chats(df[is_group], groups, saved, first_names or {})

    if direct['reason'].notna().all() and group['reason'].notna().all() and (direct['reason'] == 'one_sided').any():
        print("No two-way conversations yet: counting one-sided chats with saved contacts instead.")
        direct.loc[direct['reason'] == 'one_sided', 'reason'] = None

    sender = df['contact_id'].map(saved).astype(object)
    excluded = {name.lower() for name in EXCLUDED_CONTACTS}
    if excluded:
        for chats in (direct, group):
            left_out = chats['reason'].isna() & chats['name'].map(lambda name: str(name).lower() in excluded).astype(bool)
            chats.loc[left_out, 'reason'] = 'excluded_contact'
        sender = sender.where(~sender.astype(str).str.lower().isin(excluded))

    def of_group(column, otherwise):
        return key.map(group[column].to_dict()).astype(object).where(is_group, otherwise)

    name = key.map(direct['name'].to_dict()).astype(object).where(~is_group, sender)
    df = df.assign(contact_name=name.where(name.notna(), None), group_name=of_group('name', None),
                   group_named=of_group('named', False).astype(bool),
                   group_members=of_group('members', 0).astype(int))
    reason = key.map({**direct['reason'].to_dict(), **group['reason'].to_dict()}).astype(object)
    out = reason.notna()
    dropped = df.loc[out, ['message_id', 'year', 'is_group']].assign(reason=reason[out])
    return df[~out].reset_index(drop=True), dropped[['message_id', 'year', 'reason', 'is_group']]


def prompt_for_unresolved(df, mappings: dict, top_n: int = 30):
    """[(handle, messages)] of the biggest direct chats whose handle has no name, for manual naming."""
    chats = df[~df['is_group']].groupby('chat_key')['contact_id'].agg(['first', 'size'])
    chats = chats.sort_values('size', ascending=False, kind='stable')
    return [(h, int(n)) for h, n in chats.itertuples(index=False) if mappings.get(h) == h][:top_n]


def warn_shared_names(df, book, mappings):
    """Warn when one name is backed by several Contacts cards with overlapping activity (possibly
    two different people merged under one name)."""
    index = index_contacts(book.names)
    direct = df.loc[~df['is_group'], ['contact_name', 'contact_id', 'datetime']]
    cards = {}
    for handle in direct['contact_id'].dropna().unique():
        key = resolve_contact_key(handle, book.names, index)
        if key is not None and mappings.get(handle) == book.names[key]:  # not renamed by an override
            cards[handle] = book.card_ids[key]
    direct = direct.assign(card=direct['contact_id'].map(cards)).dropna(subset=['card'])
    several = direct.groupby('contact_name')['card'].nunique()
    for name in several[several > 1].index:
        spans = direct[direct['contact_name'] == name].groupby('card')['datetime'].agg(['min', 'max', 'size'])
        spans = spans.sort_values('min')
        # A card overlaps if it starts before an earlier card's activity ended
        if (spans['min'] < spans['max'].cummax().shift(1)).any():
            sizes = ' + '.join(f"{n:,}" for n in spans['size'].sort_values(ascending=False))
            print(f"  Note: '{name}' combines {len(spans)} Contacts cards with overlapping activity "
                  f"({sizes} msgs). If they are different people, split them in contacts_overrides.json.")
