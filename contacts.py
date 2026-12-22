"""Who is who: match phone numbers and emails to Contacts names, name the conversations, and decide
which conversations count."""
import json
import os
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
    a, b = str(a).strip(), str(b).strip()
    x, y = normalize_phone(a).lstrip('0'), normalize_phone(b).lstrip('0')
    if len(x) == len(y):
        # Equally complete, so the digits that differ matter. The exception is Russia and Kazakhstan,
        # where people write 8 (912) ... for +7 912 ...
        return len(x) == 11 and x[1:] == y[1:] and (
            (x[0], y[0]) == ('8', '7') and not a.startswith('+') or (x[0], y[0]) == ('7', '8') and not b.startswith('+'))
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


def is_bare_handle(name):
    """True when a name is only a phone number or an email. "Al 2024", "4040" and "+1 Guest" are names."""
    name = str(name or '').strip()
    return (not name or bool(_EMAIL_RE.fullmatch(name))
            or bool(re.fullmatch(r'[+\d\s().-]+', name)) and len(normalize_phone(name)) > SHORT_CODE_MAX_DIGITS)


def saved_names(mappings: dict) -> dict:
    """{handle: name} of the handles that have a name. mappings: from create_contact_mappings."""
    return {h: n for h, n in mappings.items() if n != h and not is_bare_handle(n)}


def identify_people(mappings: dict) -> dict:
    """{handle: person}, with the same value for every number and email of one person.

    Saved people are identified by their name, others by 'handle:' and their handle in one spelling:
    '+447700900142' and '07700 900142' are one person, unless a third number could be meant too.
    """
    saved = saved_names(mappings)
    unsaved = {}  # normalized -> as Messages has it. '+' sorts first, and that spelling names the country
    for handle in sorted(set(mappings) - set(saved)):
        unsaved.setdefault(normalize_handle(handle), handle)
    index = index_contacts({handle: handle for handle in unsaved.values()})

    def written_differently(handle):
        digits = normalize_phone(handle)
        for n in (9, 8):
            found = [k for k in index.get((n, digits[-n:]), []) if _could_be_same_phone(k, handle)]
            if found:
                return [normalize_handle(k) for k in found]
        return []

    spelling = {}
    for key, handle in unsaved.items():
        other = written_differently(handle)
        if len(other) == 1 and written_differently(unsaved[other[0]]) == [key]:
            spelling[key] = max(key, other[0], key=lambda k: (len(k.lstrip('0')), k))
    keys = {h: normalize_handle(h) for h in mappings if h not in saved}
    return {**saved, **{h: 'handle:' + spelling.get(key, key) for h, key in keys.items()}}


# ---------------------------------------------------------------- the address book

@dataclass
class ContactBook:
    """Names from Contacts. `names` maps a phone number (as saved, spaces removed) or email to a name."""
    names: dict = field(default_factory=dict)
    card_ids: dict = field(default_factory=dict)     # same keys -> id of the card
    first_names: dict = field(default_factory=dict)  # name -> what to call the person for short
    source: str = None                               # where it came from; None = nothing readable
    denied: bool = False                             # macOS does not let us look
    unreadable: int = 0                              # address books that could not be read
    _spelling: dict = field(default_factory=dict, repr=False)  # normalized handle -> its key in `names`
    _on_cards: dict = field(default_factory=dict, repr=False)  # normalized handle -> names of the cards it is on
    _my_handles: set = field(default_factory=set, repr=False)
    _my_names: set = field(default_factory=set, repr=False)

    @property
    def own_handles(self):
        """Numbers and emails on your own card. One that is on somebody else's card too, like the
        phone at your parents' home, is not only yours and is left out."""
        return {key for key in self._my_handles
                if self._on_cards.get(normalize_handle(key), set()) <= self._my_names}

    def add(self, card_id, first, last, nickname, organization, phones, emails, suffix=None, is_me=False):
        first, last, suffix, nickname, organization = (
            (s or '').strip() for s in (first, last, suffix, nickname, organization))
        name = f"{first} {last}".strip()
        name = f"{name} {suffix}".strip() if name else nickname or organization
        keys = [re.sub(r'[^\d+,;#x]', '', p.lower()) for p in phones if p and normalize_phone(p)]
        keys += [e.strip().lower() for e in emails if e and e.strip()]
        if is_me:
            self._my_handles.update(keys)
            self._my_names.add(name)
        if not name:
            return
        self.first_names.setdefault(name, first or name)
        spelled = {key: normalize_handle(key) for key in keys}
        # The same person in a second account: a card that repeats a number is not another card
        for old in (self._spelling.get(s) for s in spelled.values()):
            if self.names.get(old) == name:
                card_id = self.card_ids[old]
                break
        for key, normalized in spelled.items():
            on_cards = self._on_cards.setdefault(normalized, set())
            on_cards.add(name)
            if name in self._my_names and on_cards - self._my_names:
                continue  # a number you share with somebody is theirs in the report
            # A number that is on several cards, maybe written differently, goes to the last one
            old = self._spelling.get(normalized)
            self.names.pop(old, None)
            self.card_ids.pop(old, None)
            self._spelling[normalized] = key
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
                cn.CNContactNameSuffixKey, cn.CNContactNicknameKey, cn.CNContactOrganizationNameKey,
                cn.CNContactPhoneNumbersKey, cn.CNContactEmailAddressesKey]

        def add(contact, is_me=False):
            book.add(str(contact.identifier()), contact.givenName(), contact.familyName(), contact.nickname(),
                     contact.organizationName(), [str(p.value().stringValue()) for p in contact.phoneNumbers()],
                     [str(e.value()) for e in contact.emailAddresses()], contact.nameSuffix(), is_me)

        me, _ = store.unifiedMeContactWithKeysToFetch_error_(keys, None)
        if me is not None:
            add(me, is_me=True)  # first, so that the numbers you share with somebody can go to them
        request = cn.CNContactFetchRequest.alloc().initWithKeysToFetch_(keys)
        store.enumerateContactsWithFetchRequest_error_usingBlock_(request, None, lambda contact, stop: add(contact))
    except Exception as e:  # pyobjc raises its own error types
        print(f"The Contacts app could not be read ({e}).")
        return ContactBook()
    book.source = 'the Contacts app'
    return book


def get_contacts_from_addressbook() -> ContactBook:
    """ContactBook from the AddressBook databases (one per account). Needs only Full Disk Access."""
    book = ContactBook()
    where = Path(config.ADDRESSBOOK_PATH or ADDRESSBOOK_DIR)
    files = []
    try:
        if where.is_file():
            files = [where]
        else:
            os.listdir(where)  # says so when it is not allowed; rglob would find nothing
            files = sorted(where.rglob('*.abcddb'))
    except FileNotFoundError:
        pass
    except OSError:
        book.denied = True
    for path in files:
        try:
            conn = open_readonly(path, 'ZABCDRECORD')
        except (sqlite3.Error, OSError):
            book.unreadable += 1
            continue
        try:
            have = table_columns(conn, 'ZABCDRECORD')
            columns = ', '.join(c if c in have else 'NULL' for c in (
                'ZUNIQUEID', 'ZFIRSTNAME', 'ZLASTNAME', 'ZSUFFIX', 'ZNICKNAME', 'ZORGANIZATION',
                'ZCONTAINERWHERECONTACTISME'))
            handles = {}
            for kind, column, table in (('phones', 'ZFULLNUMBER', 'ZABCDPHONENUMBER'),
                                        ('emails', 'ZADDRESS', 'ZABCDEMAILADDRESS')):
                for owner, value in conn.execute(f"SELECT ZOWNER, {column} FROM {table} ORDER BY Z_PK"):
                    handles.setdefault(owner, {'phones': [], 'emails': []})[kind].append(value)
            for pk, card_id, first, last, suffix, nickname, organization, me in conn.execute(
                    f"SELECT Z_PK, {columns} FROM ZABCDRECORD ORDER BY Z_PK"):
                if pk in handles:
                    book.add(card_id or f"{path}:{pk}", first, last, nickname, organization,
                             suffix=suffix, is_me=me is not None, **handles[pk])
            book.source = 'the address book file'
        except sqlite3.Error:
            book.unreadable += 1
        finally:
            conn.close()
    return book


def load_contacts() -> ContactBook:
    """Names from the Contacts app, or else from the address book file it keeps on disk."""
    book = ContactBook() if config.ADDRESSBOOK_PATH else get_contacts_from_macos()
    return book if book.names else get_contacts_from_addressbook()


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


def _direct_chats(direct, saved, people):
    """Every direct chat (index: chat_key) with its name and the reason it does not count, if any."""
    chats = direct.groupby('chat_key').agg(
        handle=('contact_id', 'first'), total=('is_from_me', 'size'), sent=('is_from_me', 'sum'))
    chats = chats.sort_values('total', ascending=False, kind='stable')
    chats['name'] = chats['handle'].map(saved).astype(object)
    is_saved = chats['name'].notna()

    # One person can have several chats (phone and email): the two-way rule looks at all of them
    person = chats['handle'].map(people).fillna(chats.index.to_series())
    sums = chats.groupby(person)[['total', 'sent']].transform('sum')
    fewest = pd.concat([sums['sent'], sums['total'] - sums['sent']], axis=1).min(axis=1)
    two_way = fewest >= MIN_TWO_WAY_RATIO * sums['total']
    a_person = pd.Series([_can_be_a_person(h) for h in chats['handle']], index=chats.index, dtype=bool)
    real = ~is_saved & a_person & two_way & (fewest >= UNSAVED_MIN_EACH_WAY)

    labels = _unsaved_labels(chats.loc[real, 'handle'].groupby(person[real], sort=False).first())
    chats.loc[real, 'name'] = person[real].map(labels)
    chats['reason'] = None
    chats.loc[is_saved & ~two_way, 'reason'] = 'one_sided'
    chats.loc[~is_saved & ~real, 'reason'] = 'unnamed_contact'
    return chats


def _group_chats(in_groups, groups, saved, people, first_names, excluded):
    """Every group chat (index: chat_key) with name, named, members, and the reason it does not count."""
    received = in_groups[in_groups['is_from_me'] == 0]
    sent_by = {}
    for (key, handle), n in received.groupby(['chat_key', 'contact_id']).size().items():
        sent_by.setdefault(key, {})[handle] = int(n)
    rows = {}
    for key, you_wrote in in_groups.groupby('chat_key')['is_from_me'].max().items():
        group, senders = groups[key], sent_by.get(key, {})
        known = you_wrote or any(h in saved for h in (*group.members, *senders))
        # Messages per person: somebody can be in a group with a number and with an email
        names = {people.get(h, h): saved.get(h) for h in group.members or senders}
        messages = dict.fromkeys(names, 0)
        for handle, n in senders.items():
            if people.get(handle, handle) in messages:
                messages[people.get(handle, handle)] += n
        shown = [(None if str(name).lower() in excluded else name, messages[who]) for who, name in names.items()]
        label = _group_label(group, shown, first_names)
        rows[key] = (label, label == group.display_name, len(names), None if known else 'unknown_group')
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
    saved, people = saved_names(mappings), identify_people(mappings)
    excluded = {name.lower() for name in EXCLUDED_CONTACTS}
    is_group, key = df['is_group'], df['chat_key']
    direct = _direct_chats(df[~is_group], saved, people)
    group = _group_chats(df[is_group], groups, saved, people, first_names or {}, excluded)

    if direct['reason'].notna().all() and group['reason'].notna().all() and (direct['reason'] == 'one_sided').any():
        print("No two-way conversations yet: counting one-sided chats with saved contacts instead.")
        direct.loc[direct['reason'] == 'one_sided', 'reason'] = None

    sender = df['contact_id'].map(saved).astype(object)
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
    """Say so when one name stands for several Contacts cards: usually one person who has two, but it
    can be two people. Cards that repeat a number are one card, see ContactBook.add."""
    index = index_contacts(book.names)
    direct = df.loc[~df['is_group'], ['contact_name', 'contact_id']]
    cards = {}
    for handle in direct['contact_id'].dropna().unique():
        key = resolve_contact_key(handle, book.names, index)
        if key is not None and mappings.get(handle) == book.names[key]:  # not renamed by an override
            cards[handle] = book.card_ids[key]
    sizes = direct.assign(card=direct['contact_id'].map(cards)).groupby(['contact_name', 'card']).size()
    for name, of_card in sizes.groupby(level='contact_name'):
        if len(of_card) > 1:
            parts = ' + '.join(f"{n:,}" for n in sorted(of_card, reverse=True))
            print(f"  Note: '{name}' combines {len(of_card)} Contacts cards ({parts} messages). If they are different "
                  "people, give one of them another name in contacts_overrides.json.")
