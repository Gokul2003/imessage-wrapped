"""Contact, group and "me" photos for the report, as small JPEG data URIs.

    load_photos({name: [phone or email, ...]})  -> {name: data_uri}
    load_group_photos({name: [chat ROWID, ...]}) -> {name: data_uri}
    group_chat_rowids([chat_key, ...])          -> {chat_key: [chat ROWID, ...]}
    load_my_photo()                              -> data_uri or None
    initials(name)                               -> 1-2 character fallback

Everything is read-only and local. People are matched by phone number or email, because two
cards can share a name. A photo that cannot be read is left out; nothing here raises.

Photos come from the Contacts framework, or from the AddressBook database when the framework is
missing, denied or empty, or when WRAPPED_ADDRESSBOOK (a file or folder) is set. Group photos come
from chat.db (WRAPPED_DB or the `db` argument overrides the path).
"""
import base64
import os
import plistlib
import re
import sqlite3
import struct
import subprocess
import tempfile
import unicodedata
import zlib
from collections import namedtuple
from pathlib import Path
from urllib.parse import quote

SIPS = '/usr/bin/sips'
DEFAULT_CHAT_DB = '~/Library/Messages/chat.db'
JPEG_QUALITY = 80
MAX_ORIGINAL = 300 * 1000        # an unconverted original is embedded only below this size
MAX_INPUT = 40 * 1000 * 1000     # ignore absurdly large files
DIRECT_STYLE = 45                # chat.style of a one-on-one chat

# load() returns the card's images as bytes, best first (thumbnail, then full image).
_Card = namedtuple('_Card', 'name handles load')


# ---------------------------------------------------------------- public API

def load_photos(handles_by_name, size=320, normalize=None):
    """{name: data_uri} for the people who have a contact photo.

    handles_by_name: {display name: phone numbers/emails}, most used first if you know the order.
    size: the longest side in pixels, or {name: pixels}.
    normalize: optional function that turns a phone number or email into a comparable key.
    """
    if not handles_by_name:
        return {}
    try:
        cards = _framework_cards() or _database_cards()
        find = _card_finder(cards, normalize or normalize_handle)
    except Exception as e:
        print(f"Contact photos skipped: {_reason(e)}")
        return {}

    images = {}
    for name, handles in handles_by_name.items():
        try:
            found = []
            for card in _cards_for(name, _as_list(handles), find):
                found += card.load()
            if found:
                images[name] = found
        except Exception:
            continue
    return _to_data_uris(images, size)


def load_group_photos(chat_rowids_by_name, size=320, db=None):
    """{name: data_uri} for the group chats that have a photo set.

    chat_rowids_by_name: {group label: chat.ROWID values}. One group can be stored as several chat
    rows; the newest photo among them wins. db: chat.db (default: WRAPPED_DB, then your own).
    """
    if not chat_rowids_by_name:
        return {}
    try:
        db = _chat_db(db)
        guid_of = {}
        for rowid, blob in _query(db, 'SELECT ROWID, properties FROM chat WHERE properties IS NOT NULL'):
            guid = _plist_string(blob, 'groupPhotoGuid')
            if guid:
                guid_of[rowid] = guid
        files = {}
        for guid in set(guid_of.values()):
            for filename, created in _query(
                    db, 'SELECT filename, created_date FROM attachment WHERE guid = ?', (guid,)):
                if filename:
                    files[guid] = (created or 0, filename)
    except Exception as e:
        print(f"Group photos skipped: {_reason(e)}")
        return {}

    images = {}
    for name, rowids in chat_rowids_by_name.items():
        try:
            guids = {guid_of.get(int(r)) for r in _as_list(rowids)}
            newest = sorted((files[g] for g in guids if g in files), reverse=True)
            found = [_read_attachment(db, filename) for _created, filename in newest]
            if any(found):
                images[name] = [data for data in found if data]
        except Exception:
            continue
    return _to_data_uris(images, size)


def group_chat_rowids(chat_keys, db=None):
    """{chat_key: [chat.ROWID, ...]} for the groups named by extract.py's keys ('group:' + group_id).

    Chat rows are one group when they share a group_id, or have the same people and the same name.
    """
    wanted = {str(key) for key in chat_keys if key}
    if not wanted:
        return {}
    try:
        db = _chat_db(db)
        have = {row[1] for row in _query(db, 'PRAGMA table_info(chat)')}
        columns = ', '.join(c if c in have else 'NULL' for c in ('group_id', 'guid', 'display_name', 'style'))
        people = {}
        for rowid, handle in _query(db, 'SELECT j.chat_id, h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id'):
            people.setdefault(rowid, set()).add(normalize_handle(handle))
        marks = {}                        # chat row -> everything that identifies its group
        for rowid, group_id, guid, name, style in _query(db, f'SELECT ROWID, {columns} FROM chat'):
            if style != DIRECT_STYLE:
                marks[rowid] = {f'group:{group_id or guid or rowid}'}
                if people.get(rowid):
                    marks[rowid].add((frozenset(people[rowid]), (name or '').strip()))
    except Exception as e:
        print(f"Group photos skipped: {_reason(e)}")
        return {}

    found = {}
    for key in wanted:
        known, rows = {key}, set()
        while True:                       # one shared mark leads to the next
            more = {r for r, m in marks.items() if r not in rows and m & known}
            if not more:
                break
            rows |= more
            known = known.union(*(marks[r] for r in more))
        if rows:
            found[key] = sorted(rows)
    return found


def load_my_photo(size=320):
    """data_uri of the photo on the Contacts "Me" card, or None."""
    try:
        images = _framework_me() or _database_me()
    except Exception:
        return None
    return _to_data_uris({'me': images}, size).get('me')


def initials(name):
    """1-2 characters to show when there is no photo ('?' when there is nothing to use).

    'Ana Cruz' -> 'AC', 'Ana' -> 'A', 'Unsaved ·1234' -> '34', '🦊' -> '🦊'. An emoji made of several
    code points (skin tone, flag, family) is returned whole: one visible character.
    """
    text = name.strip() if isinstance(name, str) else ''
    unsaved = re.match(r'unsaved\b( email)?\D*(\d*)', text, re.I)
    if unsaved:
        return '@' if unsaved.group(1) else unsaved.group(2)[-2:] or '?'
    if re.match(r'^[+(]*\d[\d\s().-]{4,}$', text):          # a bare phone number
        return re.sub(r'\D', '', text)[-2:]
    if '@' in text and ' ' not in text:
        text = text.split('@')[0] or text

    plain = re.sub(r'\([^)]*\)', ' ', text)
    if not any(c.isalnum() for c in plain):
        plain = text
    parts = plain.split(',')[:2] if ',' in plain else plain.split()
    letters = []
    for part in parts:
        first = next((c for c in unicodedata.normalize('NFKC', part) if c.isalnum()), None)
        suffix = letters and part.lower().strip('.') in ('jr', 'sr', 'ii', 'iii', 'iv')
        if first and not suffix:
            letters.append(first.upper() if len(first.upper()) == 1 else first)
    if not letters:
        return _first_symbol(text) or '?'
    if len(letters) == 1 or 'ARABIC' in unicodedata.name(letters[0], ''):
        return letters[0]                                   # two Arabic letters would join up
    return letters[0] + letters[-1]


def normalize_handle(handle):
    """Default comparison key: lowercase email, or digits without 00 / the North American 1."""
    text = str(handle or '').strip()
    if '@' in text:
        return text.lower()
    digits = _digits(text)
    return digits[1:] if len(digits) == 11 and digits.startswith('1') else digits


# ---------------------------------------------------------------- matching

def _as_list(value):
    if value is None:
        return []
    if isinstance(value, str) or not hasattr(value, '__iter__'):
        return [value]
    return sorted(value, key=str) if isinstance(value, (set, frozenset)) else list(value)


def _digits(text):
    text = re.split(r'ext|[x,;#]', text.lower())[0]         # drop an extension
    digits = ''.join(str(int(c)) for c in text if c.isdecimal())
    return digits[2:] if digits.startswith('00') else digits


def _is_international(text):
    return bool(re.match(r'[^\d+]*(\+|00)', text))


def _card_finder(cards, normalize):
    """Return find(handle) -> cards holding that handle.

    A phone number without an exact match may match on its last 9, then 8 digits, so that
    '07700 900123' finds '+447700900123', but only when that points at a single person.
    """
    exact, tails = {}, {}
    for card in cards:
        for handle in card.handles:
            try:
                key = normalize(handle)
            except Exception:
                key = None
            if key:
                exact.setdefault(key, {})[id(card)] = card
            digits = '' if '@' in handle else _digits(handle)
            for n in (9, 8):
                if len(digits) >= n:
                    tails.setdefault(digits[-n:], []).append((digits, _is_international(handle), card))

    def find(handle):
        handle = str(handle or '').strip()
        key = normalize(handle) if handle else None
        if not key:
            return []
        if key in exact:
            return list(exact[key].values())
        digits = '' if '@' in handle else _digits(handle)
        for n in (9, 8):
            if len(digits) < n:
                continue
            # Two full international numbers that differ are different numbers.
            near = [(d, card) for d, international, card in tails.get(digits[-n:], [])
                    if not (international and _is_international(handle))]
            if near:
                found = list({id(card): card for _, card in near}.values())
                return found if len({d for d, _ in near}) == 1 or _all_same_person(found) else []
        return []

    return find


def _cards_for(name, handles, find):
    """Cards for one person, best first. Shared handles never bring in somebody else's card."""
    hits, order = {}, []
    for handle in handles:
        try:
            found = find(handle)
        except Exception:
            continue
        for card in found:
            if id(card) not in hits:
                order.append(card)
            hits[id(card)] = hits.get(id(card), 0) + 1
    order.sort(key=lambda card: (_words(card.name) != _words(name), -hits[id(card)]))
    named = [card for card in order if _same_person(card.name, name)]
    if named:
        return named
    # The display name is not the card's (a nickname or override): fine unless the cards disagree.
    return order if _all_same_person(order) else []


def _words(name):
    return unicodedata.normalize('NFKC', str(name or '')).casefold().split()


def _same_person(a, b):
    """'Ana' and 'Ana Cruz' can be one person's two cards; 'Ana Cruz' and 'Ben Cruz' cannot."""
    a, b = _words(a), _words(b)
    return not a or not b or a[0] == b[0] or set(a) <= set(b) or set(b) <= set(a)


def _all_same_person(cards):
    names = [card.name for card in cards]
    return all(_same_person(a, b) for i, a in enumerate(names) for b in names[:i])


# ---------------------------------------------------------------- Contacts framework

def _framework():
    """(Contacts module, store), or None when it must not or cannot be used."""
    if os.environ.get('WRAPPED_ADDRESSBOOK'):
        return None
    try:
        import Contacts
        return Contacts, Contacts.CNContactStore.alloc().init()
    except Exception:
        return None


def _framework_cards():
    """All cards, or [] when the framework is missing, denied or empty."""
    framework = _framework()
    if not framework:
        return []
    C, store = framework
    cards = []

    def load(identifier):
        contact, _error = store.unifiedContactWithIdentifier_keysToFetch_error_(
            identifier, [C.CNContactThumbnailImageDataKey, C.CNContactImageDataKey], None)
        return _framework_images(contact)

    def add(contact, _stop):
        name = ' '.join(filter(None, (contact.givenName(), contact.familyName()))).strip()
        handles = [str(p.value().stringValue() or '') for p in contact.phoneNumbers()]
        handles += [str(e.value() or '') for e in contact.emailAddresses()]
        identifier = contact.identifier()
        cards.append(_Card(str(name or contact.nickname() or contact.organizationName() or ''),
                           handles, lambda: load(identifier)))

    try:
        request = C.CNContactFetchRequest.alloc().initWithKeysToFetch_([
            C.CNContactIdentifierKey, C.CNContactGivenNameKey, C.CNContactFamilyNameKey,
            C.CNContactNicknameKey, C.CNContactOrganizationNameKey,
            C.CNContactPhoneNumbersKey, C.CNContactEmailAddressesKey])
        store.enumerateContactsWithFetchRequest_error_usingBlock_(request, None, add)
    except Exception:
        return []
    return cards


def _framework_me():
    framework = _framework()
    if not framework:
        return []
    C, store = framework
    try:
        contact, _error = store.unifiedMeContactWithKeysToFetch_error_(
            [C.CNContactThumbnailImageDataKey, C.CNContactImageDataKey], None)
        return _framework_images(contact)
    except Exception:
        return []


def _framework_images(contact):
    if contact is None:
        return []
    return [bytes(data) for data in (contact.thumbnailImageData(), contact.imageData()) if data]


# ---------------------------------------------------------------- AddressBook database

def _query(db, sql, params=()):
    """Run one read-only query and return all rows."""
    # Even a read-only connection creates -wal/-shm files when there are none; immutable does not,
    # and without a -wal file there are no recent changes to miss.
    immutable = '' if os.path.exists(f'{db}-wal') else '&immutable=1'
    con = sqlite3.connect(f"file:{quote(str(db))}?mode=ro{immutable}", uri=True)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def _database_files():
    override = os.environ.get('WRAPPED_ADDRESSBOOK')
    root = Path(override or '~/Library/Application Support/AddressBook').expanduser()
    if root.is_file():
        return [root]
    os.listdir(root)                  # raises when the folder is missing or access is denied
    files = sorted(root.glob('**/AddressBook-v*.abcddb'))
    if not files:
        raise FileNotFoundError('no Contacts database found')
    return files


def _database_cards():
    """Cards from every account's database. Raises only when none of them can be read."""
    cards, error = [], None
    files = _database_files()
    for db in files:
        try:
            cards += _read_cards(db)
        except Exception as e:
            error = e
    if error and not cards:
        raise error
    return cards


def _read_cards(db):
    columns = {row[1] for row in _query(db, 'PRAGMA table_info(ZABCDRECORD)')}
    wanted = ('ZFIRSTNAME', 'ZLASTNAME', 'ZNICKNAME', 'ZORGANIZATION', 'ZLINKID')
    select = ', '.join(c if c in columns else 'NULL' for c in wanted)
    handles = {}
    for sql in ('SELECT ZOWNER, ZFULLNUMBER FROM ZABCDPHONENUMBER',
                'SELECT ZOWNER, ZADDRESS FROM ZABCDEMAILADDRESS'):
        for owner, handle in _query(db, sql):
            if handle:
                handles.setdefault(owner, []).append(str(handle))

    people = {}                       # linked cards are one person, as in the Contacts app
    for pk, first, last, nickname, company, link in _query(db, f'SELECT Z_PK, {select} FROM ZABCDRECORD'):
        name = ' '.join(filter(None, (first, last))).strip() or nickname or company or ''
        person = people.setdefault(link or pk, ([], [], []))
        person[0].append(name)
        person[1].extend(handles.get(pk, []))
        person[2].append(pk)
    return [_Card(max(names, key=len), found, lambda pks=pks: _database_images(db, pks))
            for names, found, pks in people.values() if found]


def _database_me():
    images = []
    for db in _database_files():
        try:
            columns = {row[1] for row in _query(db, 'PRAGMA table_info(ZABCDRECORD)')}
            pks = []
            if 'ZME' in columns:
                pks += _query(db, 'SELECT ZME FROM ZABCDRECORD WHERE ZME IS NOT NULL')
            if 'ZCONTAINERWHERECONTACTISME' in columns:
                pks += _query(db, 'SELECT Z_PK FROM ZABCDRECORD'
                                  ' WHERE ZCONTAINERWHERECONTACTISME IS NOT NULL')
            images += _database_images(db, sorted({pk for pk, in pks}))
        except Exception:
            continue
    return images


def _database_images(db, pks):
    """Image bytes for these records: all thumbnails first, then the full images."""
    columns = {row[1] for row in _query(db, 'PRAGMA table_info(ZABCDRECORD)')}
    images = []
    for column in ('ZTHUMBNAILIMAGEDATA', 'ZIMAGEDATA'):
        if column not in columns:
            continue
        for pk in pks:
            for blob, in _query(db, f'SELECT {column} FROM ZABCDRECORD WHERE Z_PK = ?', (pk,)):
                try:
                    data = _decode_blob(blob, db)
                except Exception:
                    data = None
                if data:
                    images.append(data)
    return images


def _decode_blob(blob, db):
    """Core Data marks each image: 1 = the bytes follow, 2 = the name of a file beside the database."""
    blob = bytes(blob or b'')
    if blob[:1] == b'\x01':
        return blob[1:]
    if blob[:1] == b'\x02':
        ref = blob[1:].rstrip(b'\0').decode('ascii')
        if not re.match(r'^[0-9A-Fa-f-]{32,36}$', ref):
            return None
        return _read_file(db.parent / f'.{db.stem}_SUPPORT' / '_EXTERNAL_DATA' / ref)
    return blob


def _read_file(path):
    return path.read_bytes() if path.stat().st_size <= MAX_INPUT else None


def _reason(error):
    if isinstance(error, PermissionError) or 'authorization denied' in str(error):
        return 'no access (allow your terminal in System Settings > Privacy & Security > Full Disk Access)'
    if isinstance(error, FileNotFoundError) or 'unable to open' in str(error):
        return 'database not found or not readable'
    return f'database could not be read ({type(error).__name__})'


# ---------------------------------------------------------------- group photos in chat.db

def _chat_db(path=None):
    return Path(path or os.environ.get('WRAPPED_DB') or DEFAULT_CHAT_DB).expanduser()


def _read_attachment(db, filename):
    path = Path(filename).expanduser()
    if db != _chat_db(DEFAULT_CHAT_DB) and '/Attachments/' in filename:       # a copy: look beside it first
        beside = db.parent / 'Attachments' / filename.split('/Attachments/', 1)[1]
        path = beside if beside.exists() else path
    try:
        return _read_file(path)       # missing when the file was offloaded to iCloud
    except OSError:
        return None


def _plist_string(blob, wanted):
    """The string stored under one top-level key of a binary property list, or None.

    plistlib rejects the whole of many real chat.properties values (they hold dates before year 1),
    so this reads only the keys and the one value.
    """
    try:
        blob = bytes(blob)
        if not blob.startswith(b'bplist'):
            value = plistlib.loads(blob).get(wanted)
            return value if isinstance(value, str) else None
        if wanted.encode() not in blob:
            return None
        offset_size, ref_size, _count, top, table = struct.unpack('>6xBBQQQ', blob[-32:])

        def number(at, size):
            return int.from_bytes(blob[at:at + size], 'big')

        def open_object(index):
            """(type, length, position of the contents)"""
            at = number(table + index * offset_size, offset_size)
            kind, length = blob[at] >> 4, blob[at] & 15
            at += 1
            if length == 15:          # the real length follows as an integer object
                size = 1 << (blob[at] & 15)
                length, at = number(at + 1, size), at + 1 + size
            return kind, length, at

        def string(index):
            kind, length, at = open_object(index)
            if kind == 5:
                return blob[at:at + length].decode('ascii')
            return blob[at:at + 2 * length].decode('utf-16-be') if kind == 6 else None

        kind, length, at = open_object(top)
        if kind != 13:
            return None
        for i in range(length):
            if string(number(at + i * ref_size, ref_size)) == wanted:
                return string(number(at + (length + i) * ref_size, ref_size))
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- image conversion

def _to_data_uris(images, size):
    """{key: [bytes, best first]} -> {key: data_uri}. A later image is used when an earlier one fails."""
    if isinstance(size, dict):
        done = {}
        for pixels in sorted({size[k] for k in images}):
            done.update(_to_data_uris({k: v for k, v in images.items() if size[k] == pixels}, pixels))
        return done
    done, turn = {}, 0
    try:
        while True:
            batch = {k: v[turn] for k, v in images.items() if len(v) > turn and k not in done}
            if not batch and not any(len(v) > turn for v in images.values()):
                return done
            done.update(_convert(batch, max(16, int(size))))
            turn += 1
    except Exception as e:
        print(f"Some photos were skipped: {type(e).__name__}")
        return done


def _convert(batch, size):
    """Shrink and re-encode a batch with sips. Returns {key: data_uri} for those that worked."""
    batch = {k: data for k, data in batch.items() if _is_image(data)}
    if not batch:
        return {}
    uris = {}
    with tempfile.TemporaryDirectory(prefix='wrapped-photos-') as tmp:
        out = os.path.join(tmp, 'out')
        os.mkdir(out)
        names = {}
        for i, (key, data) in enumerate(batch.items()):
            names[key] = f'{i:04d}'
            with open(os.path.join(tmp, names[key]), 'wb') as f:
                f.write(data)
        # -Z also enlarges, so photos that are already small are only re-encoded.
        longest = _longest_sides(tmp, names.values())
        small = [n for n in names.values() if 0 < longest.get(n, 0) <= size]
        large = [n for n in names.values() if n not in small]
        for group, resize in ((small, []), (large, ['-Z', str(size)])):
            args = resize + ['-s', 'format', 'jpeg', '-s', 'formatOptions', str(JPEG_QUALITY)]
            paths = [os.path.join(tmp, n) for n in group]
            if paths and _sips(args + paths + ['--out', out]) is None and len(paths) > 1:
                for path in paths:                      # one file broke the whole run
                    _sips(args + [path, '--out', out], timeout=10)
        written = {f.split('.')[0]: os.path.join(out, f) for f in os.listdir(out)}
        for key, name in names.items():
            jpeg = None
            if name in written:
                with open(written[name], 'rb') as f:
                    jpeg = _clean_jpeg(f.read())
            if jpeg:
                uris[key] = _data_uri('jpeg', jpeg)
            elif len(batch[key]) < MAX_ORIGINAL:
                jpeg, png = _clean_jpeg(batch[key]), _clean_png(batch[key])
                if jpeg or png:
                    uris[key] = _data_uri('jpeg', jpeg) if jpeg else _data_uri('png', png)
    return uris


def _data_uri(kind, data):
    return f"data:image/{kind};base64,{base64.b64encode(data).decode('ascii')}"


def _is_image(data):
    return (data.startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF8', b'II*\0', b'MM\0*', b'BM'))
            or data[4:8] == b'ftyp' or (data[:4] == b'RIFF' and data[8:12] == b'WEBP'))


def _sips(args, timeout=60):
    """Output text, or None when sips is missing, crashed or hung. One bad file is not a crash."""
    try:
        run = subprocess.run([SIPS] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return run.stdout.decode('utf-8', 'replace') if run.returncode >= 0 else None


def _longest_sides(folder, names):
    """{file name: longest side in pixels} for the files sips can read."""
    paths = [os.path.join(folder, n) for n in names]
    sides, current = {}, None
    for line in (_sips(['-g', 'pixelWidth', '-g', 'pixelHeight'] + paths) or '').splitlines():
        if not line.startswith(' '):
            current = os.path.basename(line.strip())
        else:
            value = line.split(':')[-1].strip()
            if value.isdigit():
                sides[current] = max(sides.get(current, 0), int(value))
    return sides


def _clean_jpeg(data):
    """The JPEG without EXIF, GPS, XMP, IPTC, comments or trailing data; None if it is not a whole JPEG.

    The colour profile stays, and so does the rotation flag, in a new EXIF block of its own.
    """
    if not data.startswith(b'\xff\xd8\xff'):
        return None
    head, body, frame, at = b'\xff\xd8', b'', False, 2
    while at + 4 <= len(data) and data[at] == 0xff:
        marker = data[at + 1]
        if marker == 0xff:            # padding
            at += 1
            continue
        length = struct.unpack('>H', data[at + 2:at + 4])[0]
        segment, content = data[at:at + 2 + length], data[at + 4:at + 2 + length]
        if length < 2 or len(segment) < 2 + length:
            return None
        if marker == 0xda:
            end = data.find(b'\xff\xd9', at)
            return head + body + data[at:end + 2] if frame and end > 0 else None
        if marker == 0xe0 and content.startswith(b'JFIF\0'):
            head += segment
        elif marker == 0xe1 and content.startswith(b'Exif\0\0'):
            turn = _exif_orientation(content[6:])
            if 2 <= turn <= 8:
                body += (b'\xff\xe1\x00\x22Exif\0\0MM\0*\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01'
                         + struct.pack('>HHI', turn, 0, 0))
        elif (marker == 0xe2 and content.startswith(b'ICC_PROFILE\0')) or marker == 0xee:
            body += segment
        elif marker < 0xe0:           # frame, tables, restart interval; not APPn or comments
            frame = frame or (0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc))
            body += segment
        at += 2 + length
    return None


def _exif_orientation(tiff):
    try:
        end = {b'II': '<', b'MM': '>'}[tiff[:2]]
        at = struct.unpack(end + 'I', tiff[4:8])[0]
        for i in range(struct.unpack(end + 'H', tiff[at:at + 2])[0]):
            entry = tiff[at + 2 + 12 * i:at + 14 + 12 * i]
            if struct.unpack(end + 'H', entry[:2])[0] == 0x112:
                return struct.unpack(end + 'H', entry[8:10])[0]
    except (KeyError, struct.error):
        pass
    return 1


def _clean_png(data):
    """The PNG with only the chunks needed to draw it; None if it is damaged or not a PNG."""
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        return None
    kept, at = data[:8], 8
    while at + 12 <= len(data):
        length = struct.unpack('>I', data[at:at + 4])[0]
        chunk = data[at:at + 12 + length]
        kind = chunk[4:8]
        if len(chunk) < 12 + length or zlib.crc32(chunk[4:-4]) & 0xffffffff != struct.unpack('>I', chunk[-4:])[0]:
            return None
        if kind in (b'IHDR', b'PLTE', b'tRNS', b'IDAT', b'gAMA', b'cHRM', b'sRGB', b'iCCP', b'IEND'):
            kept += chunk
        if kind == b'IEND':
            return kept
        at += 12 + length
    return None


# ---------------------------------------------------------------- initials helper

def _first_symbol(text):
    """The first emoji or symbol, with everything that belongs to it."""
    def is_flag(c):
        return 0x1F1E6 <= ord(c) <= 0x1F1FF

    text = text.lstrip()
    start = next((i for i, c in enumerate(text) if unicodedata.category(c) in ('So', 'Sm', 'Sk', 'Sc', 'Cn')), None)
    if start is None:
        return ''
    out = text[start]
    for c in text[start + 1:]:
        joins = (out[-1] == '\u200d' or c in '\u200d\ufe0f\u20e3' or 0x1F3FB <= ord(c) <= 0x1F3FF
                 or 0xE0020 <= ord(c) <= 0xE007F or (len(out) == 1 and is_flag(out) and is_flag(c)))
        if not joins:
            break
        out += c
    return out.rstrip('\u200d')
