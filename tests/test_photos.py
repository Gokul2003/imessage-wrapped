"""Tests for photos.py. Everything runs on generated images and fake databases in tmp_path."""
import base64
import os
import plistlib
import sqlite3
import struct
import subprocess
import sys
import tempfile
import zlib
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import photos  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists(photos.SIPS), reason='needs macOS sips')

RED, GREEN, BLUE = (255, 0, 0), (0, 200, 0), (0, 0, 255)


# ---------------------------------------------------------------- image helpers

def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)


def png(color, width=64, height=64, extra=b''):
    """A one-colour PNG. A 4-tuple colour gives an alpha channel."""
    rows = (b'\0' + bytes(color) * width) * height
    header = struct.pack('>IIBBBBB', width, height, 8, 6 if len(color) == 4 else 2, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + extra
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def sips(data, fmt):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = os.path.join(tmp, 'in'), os.path.join(tmp, 'out.' + fmt)
        Path(src).write_bytes(data)
        subprocess.run([photos.SIPS, '-s', 'format', fmt, src, '--out', out],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return Path(out).read_bytes()


def jpeg(color, width=64, height=64):
    return sips(png(color, width, height), 'jpeg')


def exif(orientation):
    """An EXIF segment with an orientation and a GPS position."""
    ifd = (b'MM\0*' + struct.pack('>IH', 8, 2) + struct.pack('>HHIHH', 0x112, 3, 1, orientation, 0)
           + struct.pack('>HHII', 0x8825, 4, 1, 38) + struct.pack('>I', 0))
    gps = (struct.pack('>H', 2) + struct.pack('>HHI', 1, 2, 2) + b'N\0\0\0'
           + struct.pack('>HHII', 2, 5, 3, 68) + struct.pack('>I', 0) + struct.pack('>6I', 40, 1, 44, 1, 55, 1))
    body = b'Exif\0\0' + ifd + gps
    return b'\xff\xe1' + struct.pack('>H', len(body) + 2) + body


def with_exif(data, orientation=1):
    return data[:2] + exif(orientation) + data[2:]


def decode(uri):
    kind, payload = uri.split(';base64,')
    return kind, base64.b64decode(payload)


def look(uri):
    """(width, height, colour of the middle pixel) of a data URI."""
    bmp = sips(decode(uri)[1], 'bmp')
    start, = struct.unpack('<I', bmp[10:14])
    width, height, _planes, bits = struct.unpack('<iiHH', bmp[18:30])
    stride = (width * bits // 8 + 3) // 4 * 4
    at = start + abs(height) // 2 * stride + width // 2 * (bits // 8)
    return width, abs(height), (bmp[at + 2], bmp[at + 1], bmp[at])


def is_color(uri, color):
    return all(abs(a - b) < 12 for a, b in zip(look(uri)[2], color))


# ---------------------------------------------------------------- fake Contacts database

class FakeBook:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / 'AddressBook-v22.abcddb'
        self.external = self.folder / '.AddressBook-v22_SUPPORT' / '_EXTERNAL_DATA'
        self.external.mkdir(parents=True)
        self.run('CREATE TABLE ZABCDRECORD (Z_PK INTEGER PRIMARY KEY, ZFIRSTNAME, ZLASTNAME, ZNICKNAME,'
                 ' ZORGANIZATION, ZLINKID, ZME INTEGER, ZCONTAINERWHERECONTACTISME INTEGER,'
                 ' ZTHUMBNAILIMAGEDATA BLOB, ZIMAGEDATA BLOB)')
        self.run('CREATE TABLE ZABCDPHONENUMBER (Z_PK INTEGER PRIMARY KEY, ZOWNER INTEGER, ZFULLNUMBER)')
        self.run('CREATE TABLE ZABCDEMAILADDRESS (Z_PK INTEGER PRIMARY KEY, ZOWNER INTEGER, ZADDRESS)')

    def run(self, sql, params=()):
        con = sqlite3.connect(str(self.path))
        try:
            row = con.execute(sql, params).lastrowid
            con.commit()
            return row
        finally:
            con.close()

    def inline(self, data):
        return b'\x01' + data

    def in_file(self, data):
        name = '00000000-0000-4000-8000-%012X' % len(list(self.external.iterdir()))
        (self.external / name).write_bytes(data)
        return b'\x02' + name.encode() + b'\0'

    def card(self, first, last=None, phones=(), emails=(), thumb=None, full=None, link=None):
        pk = self.run('INSERT INTO ZABCDRECORD (ZFIRSTNAME, ZLASTNAME, ZLINKID, ZTHUMBNAILIMAGEDATA, ZIMAGEDATA)'
                      ' VALUES (?, ?, ?, ?, ?)', (first, last, link, thumb, full))
        for p in phones:
            self.run('INSERT INTO ZABCDPHONENUMBER (ZOWNER, ZFULLNUMBER) VALUES (?, ?)', (pk, p))
        for e in emails:
            self.run('INSERT INTO ZABCDEMAILADDRESS (ZOWNER, ZADDRESS) VALUES (?, ?)', (pk, e))
        return pk


@pytest.fixture
def book(tmp_path, monkeypatch):
    root = tmp_path / 'Address Book #1'            # spaces and # must survive the sqlite URI
    monkeypatch.setenv('WRAPPED_ADDRESSBOOK', str(root))
    return FakeBook(root / 'Sources' / 'A')


@pytest.fixture(autouse=True)
def private_tmp(tmp_path, monkeypatch):
    """Every test also checks that no temporary folder is left behind."""
    folder = tmp_path / 'tmp'
    folder.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(folder))
    yield
    assert list(folder.iterdir()) == []


# ---------------------------------------------------------------- load_photos: formats

def test_inline_external_and_png(book):
    book.card('Ana', phones=['(212) 555-0101'], thumb=book.inline(jpeg(RED)))
    book.card('Ben', phones=['(212) 555-0102'], thumb=book.in_file(jpeg(GREEN)))
    book.card('Cy', phones=['(212) 555-0103'], thumb=book.inline(png(BLUE)))
    got = photos.load_photos({'Ana': ['+12125550101'], 'Ben': ['+12125550102'], 'Cy': ['+12125550103']})
    assert list(got) == ['Ana', 'Ben', 'Cy']
    assert all(uri.startswith('data:image/jpeg;base64,') for uri in got.values())
    assert is_color(got['Ana'], RED) and is_color(got['Ben'], GREEN) and is_color(got['Cy'], BLUE)


def test_heic(book):
    book.card('Ana', phones=['2125550101'], thumb=book.in_file(sips(png(RED, 400, 400), 'heic')))
    got = photos.load_photos({'Ana': ['+12125550101']})
    assert got['Ana'].startswith('data:image/jpeg') and look(got['Ana'])[:2] == (320, 320)
    assert is_color(got['Ana'], RED)


def test_transparent_png_gets_a_white_background(book):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(png((0, 0, 0, 0))))
    book.card('Ben', phones=['2125550102'], thumb=book.inline(png((0, 0, 0, 0), 500, 500)))
    got = photos.load_photos({'Ana': ['2125550101'], 'Ben': ['2125550102']})
    assert is_color(got['Ana'], (255, 255, 255)) and is_color(got['Ben'], (255, 255, 255))


def test_size_is_a_limit_and_small_photos_are_not_enlarged(book):
    book.card('Big', phones=['2125550101'], thumb=book.inline(jpeg(RED, 800, 600)))
    book.card('Tall', phones=['2125550102'], thumb=book.inline(jpeg(RED, 200, 400)))
    book.card('Small', phones=['2125550103'], thumb=book.inline(jpeg(RED, 100, 60)))
    people = {'Big': ['2125550101'], 'Tall': ['2125550102'], 'Small': ['2125550103']}
    sizes = {name: look(uri)[:2] for name, uri in photos.load_photos(people).items()}
    assert sizes == {'Big': (320, 240), 'Tall': (160, 320), 'Small': (100, 60)}
    assert look(photos.load_photos(people, size=50)['Small'])[0] == 50


def test_thumbnail_wins_over_full_image_and_full_is_the_fallback(book):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(RED)), full=book.inline(jpeg(BLUE)))
    book.card('Ben', phones=['2125550102'], full=book.in_file(jpeg(BLUE)))
    book.card('Cy', phones=['2125550103'], thumb=book.inline(b'\xff\xd8\xff\xe0 broken'), full=book.inline(jpeg(GREEN)))
    got = photos.load_photos({'Ana': ['2125550101'], 'Ben': ['2125550102'], 'Cy': ['2125550103']})
    assert is_color(got['Ana'], RED) and is_color(got['Ben'], BLUE) and is_color(got['Cy'], GREEN)


def test_one_bad_photo_skips_only_that_person(book, capsys):
    whole = jpeg(RED, 300, 300)
    bad = {
        'Corrupt': book.inline(b'\xff\xd8\xff\xe0' + bytes(range(256)) * 9),
        'Text': book.inline(b'not an image'),
        'Empty': book.inline(b''),
        'Zero': b'',
        'Gone': b'\x0200000000-0000-4000-8000-00000000FFFF\0',
        'Escape': b'\x02../../AddressBook-v22.abcddb\0',
        'Odd': b'\x02\xff\xfe\xfd',
    }
    people = {}
    for i, (name, blob) in enumerate(bad.items()):
        book.card(name, phones=[f'212555{110 + i:04d}'], thumb=blob)
        people[name] = [f'+1212555{110 + i:04d}']
    book.card('Good', phones=['2125550101'], thumb=book.inline(whole))
    people['Good'] = ['2125550101']
    assert list(photos.load_photos(people)) == ['Good']
    assert 'Traceback' not in capsys.readouterr().out


# ---------------------------------------------------------------- load_photos: matching

def test_two_cards_with_the_same_name_are_told_apart_by_handle(book):
    book.card('Sam', 'Lee', phones=['2125550101'], thumb=book.inline(jpeg(RED)))
    book.card('Sam', 'Lee', phones=['2125550102'], thumb=book.inline(jpeg(BLUE)))
    book.card('Sam', 'Lee', phones=['2125550103'])
    assert is_color(photos.load_photos({'Sam Lee': ['+12125550101']})['Sam Lee'], RED)
    assert is_color(photos.load_photos({'Sam Lee': ['+12125550102']})['Sam Lee'], BLUE)
    assert photos.load_photos({'Sam Lee': ['+12125550103']}) == {}      # never by name alone
    assert photos.load_photos({'Sam Lee': []}) == {}


def test_email_match_ignores_case(book):
    book.card('Ana', emails=['Ana.Test@Example.com'], thumb=book.inline(jpeg(RED)))
    assert is_color(photos.load_photos({'Ana': 'ana.test@example.COM'})['Ana'], RED)
    assert photos.load_photos({'Ana': ['other@example.com']}) == {}


@pytest.mark.parametrize('saved, handle', [
    ('07700 900123', '+447700900123'),            # national form with a leading 0
    ('+44 7700 900123', '+447700900123'),
    ('0044 7700 900123', '+447700900123'),
    ('\u202a+44 7700\u00a0900123\u202c', '+447700900123'),
    ('8 (999) 999-99-99', '+7' + '9' * 10),
    ('1 (212) 555-0101', '2125550101'),
    ('(212) 555-0101 ext. 7', '+12125550101'),
    ('\u0660\u0667\u0667\u0660\u0660 \u0669\u0660\u0660\u0661\u0662\u0663', '+447700900123'),
])
def test_phone_formats(book, saved, handle):
    book.card('Ana', phones=[saved], thumb=book.inline(jpeg(RED)))
    assert list(photos.load_photos({'Ana': [handle]})) == ['Ana']


@pytest.mark.parametrize('saved, handle', [
    ('+44 7700 900123', '+17700900123'),          # two different countries
    ('50155', '+12125550155'),                    # short codes match exactly only
    ('555-0101', '+12125550101'),
])
def test_phones_that_must_not_match(book, saved, handle):
    book.card('Ana', phones=[saved], thumb=book.inline(jpeg(RED)))
    assert photos.load_photos({'Ana': [handle]}) == {}


def test_ambiguous_suffix_is_not_guessed(book):
    book.card('Ana', phones=['0111 139201234'], thumb=book.inline(jpeg(RED)))
    book.card('Ben', phones=['0222 139201234'], thumb=book.inline(jpeg(BLUE)))
    assert photos.load_photos({'Cy': ['+4917139201234'], 'Ana': ['+4917139201234']}) == {}


def test_shared_handle_never_gives_somebody_elses_photo(book):
    book.card('Ana', 'Cruz', phones=['2125550101'], emails=['home@example.com'])
    book.card('Ben', 'Cruz', phones=['2125550102'], emails=['home@example.com'], thumb=book.inline(jpeg(BLUE)))
    got = photos.load_photos({'Ana Cruz': ['home@example.com'], 'Ben Cruz': ['home@example.com'],
                              'Family': ['home@example.com']})
    assert list(got) == ['Ben Cruz']


def test_duplicate_cards_and_overridden_names(book):
    book.card('Ana', phones=['2125550101'])
    book.card('Ana', 'Cruz', phones=['+1 212 555 0101'], thumb=book.inline(jpeg(RED)))
    assert list(photos.load_photos({'Ana': ['+12125550101']})) == ['Ana']
    assert list(photos.load_photos({'Best friend': ['+12125550101']})) == ['Best friend']


def test_linked_cards_and_several_accounts(book):
    book.card('Ana', phones=['2125550101'], link='L1')
    book.card('Ana', emails=['ana@example.com'], thumb=book.inline(jpeg(RED)), link='L1')
    other = FakeBook(book.folder.parent / 'B')
    other.card('Ben', phones=['2125550102'], thumb=other.in_file(jpeg(BLUE)))
    got = photos.load_photos({'Ana': ['2125550101'], 'Ben': ['2125550102']})
    assert is_color(got['Ana'], RED) and is_color(got['Ben'], BLUE)


def test_custom_normalize_and_odd_input(book):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(RED)))
    assert list(photos.load_photos({'Ana': {'+12125550101'}}, normalize=lambda h: h[-4:])) == ['Ana']

    def picky(handle):
        if handle == 'boom':
            raise ValueError(handle)
        return photos.normalize_handle(handle)
    people = {'Ana': ['boom', None, '', float('nan'), 'urn:biz:x', '2125550101'], 'Ben': None, 'Cy': 5}
    assert list(photos.load_photos(people, normalize=picky)) == ['Ana']
    assert photos.load_photos({}) == {} and photos.load_photos(None) == {}


# ---------------------------------------------------------------- Contacts framework, faked

class Value:
    """Stands in for any Objective-C object: every attribute is a method returning that value."""
    def __init__(self, **values):
        self.values = values

    def __getattr__(self, name):
        return lambda: self.values.get(name)


def fake_contacts(people, me=None):
    """A Contacts module holding [(identifier, given name, number, thumbnail)]."""
    cards = {i: Value(identifier=i, givenName=given, thumbnailImageData=thumb, emailAddresses=[],
                      phoneNumbers=[Value(value=Value(stringValue=number))])
             for i, given, number, thumb in people}

    class Store:
        def init(self):
            return self

        def enumerateContactsWithFetchRequest_error_usingBlock_(self, _request, _error, block):
            for card in cards.values():
                block(card, None)
            return bool(cards), None

        def unifiedContactWithIdentifier_keysToFetch_error_(self, identifier, _keys, _error):
            return cards[identifier], None

        def unifiedMeContactWithKeysToFetch_error_(self, _keys, _error):
            return cards.get(me), None

    class Module:
        CNContactStore = type('CNContactStore', (), {'alloc': staticmethod(Store)})
        CNContactFetchRequest = type('Request', (), {'alloc': staticmethod(
            lambda: type('R', (), {'initWithKeysToFetch_': lambda self, keys: keys})())})

        def __getattr__(self, name):
            return name
    return Module()


def test_framework_is_used_first(book, monkeypatch):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(BLUE)))
    people = [('1', 'Ana', '(212) 555-0101', jpeg(RED)), ('2', 'Ben', '(212) 555-0102', None)]
    monkeypatch.setitem(sys.modules, 'Contacts', fake_contacts(people, me='1'))
    wanted = {'Ana': ['+12125550101'], 'Ben': ['+12125550102']}
    assert is_color(photos.load_photos(wanted)['Ana'], BLUE)            # WRAPPED_ADDRESSBOOK is set
    monkeypatch.delenv('WRAPPED_ADDRESSBOOK')
    got = photos.load_photos(wanted)
    assert list(got) == ['Ana'] and is_color(got['Ana'], RED) and is_color(photos.load_my_photo(), RED)


@pytest.mark.parametrize('module', [None, 'denied'])
def test_database_is_used_when_the_framework_is_missing_or_denied(tmp_path, monkeypatch, capsys, module):
    home = FakeBook(tmp_path / 'home' / 'Library' / 'Application Support' / 'AddressBook' / 'Sources' / 'A')
    home.card('Ana', phones=['2125550101'], thumb=home.inline(jpeg(RED)))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.delenv('WRAPPED_ADDRESSBOOK', raising=False)
    monkeypatch.setitem(sys.modules, 'Contacts', fake_contacts([]) if module else None)
    assert list(photos.load_photos({'Ana': ['+12125550101']})) == ['Ana']
    assert photos.load_my_photo() is None and capsys.readouterr().out == ''


# ---------------------------------------------------------------- failures

def test_missing_database_is_one_note(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('WRAPPED_ADDRESSBOOK', str(tmp_path / 'nowhere'))
    monkeypatch.setenv('WRAPPED_DB', str(tmp_path / 'nowhere.db'))
    assert photos.load_photos({'Ana': ['2125550101']}) == {}
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert photos.load_group_photos({'Team': [1]}) == {}
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert photos.load_my_photo() is None
    assert not (tmp_path / 'nowhere.db').exists()


def test_denied_and_garbage_databases(tmp_path, monkeypatch, capsys):
    root = tmp_path / 'denied'
    root.mkdir()
    monkeypatch.setenv('WRAPPED_ADDRESSBOOK', str(root))
    root.chmod(0)
    try:
        assert photos.load_photos({'Ana': ['2125550101']}) == {}
    finally:
        root.chmod(0o700)
    assert 'Full Disk Access' in capsys.readouterr().out
    (root / 'AddressBook-v22.abcddb').write_bytes(b'garbage' * 500)
    monkeypatch.setenv('WRAPPED_DB', str(root / 'AddressBook-v22.abcddb'))
    assert photos.load_photos({'Ana': ['2125550101']}) == {}
    assert photos.load_group_photos({'Team': [1]}) == {}
    out = capsys.readouterr().out
    assert len(out.splitlines()) == 2 and 'Traceback' not in out


def test_one_broken_account_does_not_hide_the_others(book):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(RED)))
    broken = book.folder.parent / 'Broken'
    broken.mkdir()
    (broken / 'AddressBook-v22.abcddb').write_bytes(b'garbage' * 500)
    assert list(photos.load_photos({'Ana': ['2125550101']})) == ['Ana']


def test_old_schema_without_optional_columns(tmp_path, monkeypatch):
    path = tmp_path / 'old.abcddb'
    con = sqlite3.connect(str(path))
    con.executescript('CREATE TABLE ZABCDRECORD (Z_PK INTEGER PRIMARY KEY, ZFIRSTNAME, ZLASTNAME, ZTHUMBNAILIMAGEDATA);'
                      'CREATE TABLE ZABCDPHONENUMBER (ZOWNER, ZFULLNUMBER);'
                      'CREATE TABLE ZABCDEMAILADDRESS (ZOWNER, ZADDRESS);'
                      "INSERT INTO ZABCDPHONENUMBER VALUES (1, '2125550101');")
    con.execute("INSERT INTO ZABCDRECORD VALUES (1, 'Ana', NULL, ?)", (jpeg(RED),))     # no marker byte
    con.commit()
    con.close()
    monkeypatch.setenv('WRAPPED_ADDRESSBOOK', str(path))
    assert list(photos.load_photos({'Ana': ['2125550101']})) == ['Ana']
    assert photos.load_my_photo() is None


@pytest.mark.parametrize('live', [False, True])
def test_databases_are_not_changed(book, live):
    """WAL databases like the real ones: in use by another program, or a copy in a read-only folder."""
    con = sqlite3.connect(str(book.path))
    con.execute('PRAGMA journal_mode=WAL')
    if not live:
        con.close()
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(RED)))
    if live:                                       # recent changes sit in the -wal file
        con.execute("UPDATE ZABCDRECORD SET ZFIRSTNAME = 'Ana'")
        con.commit()
    else:
        con = sqlite3.connect(str(book.path))
        con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        con.close()
        for extra in book.folder.glob('*-*.abcddb-*'):
            extra.unlink()
        book.folder.chmod(0o500)

    def state():
        return {p.name: p.read_bytes() for p in book.folder.rglob('*') if p.is_file() and p.suffix != '.abcddb-shm'}
    before = state()
    assert len(before) == (2 if live else 1)
    try:
        assert list(photos.load_photos({'Ana': ['2125550101']})) == ['Ana']
        assert photos.load_my_photo() is None
        assert state() == before
    finally:
        book.folder.chmod(0o700)
        con.close()


# ---------------------------------------------------------------- sips and metadata

def test_without_sips_only_small_whole_originals_are_embedded(book, monkeypatch):
    noise = os.urandom(photos.MAX_ORIGINAL)
    people = {}
    for i, (name, data) in enumerate({
        'Jpeg': with_exif(jpeg(RED), 6), 'Png': png(BLUE, extra=chunk(b'tEXt', b'Comment\0secret place')),
        'Heic': sips(png(RED), 'heic'), 'Huge': png(RED, extra=chunk(b'teSt', noise)),
        'Cut': jpeg(RED)[:-200], 'CutPng': png(RED)[:-20],
    }.items()):
        book.card(name, phones=[f'21255501{i:02d}'], thumb=book.in_file(data))
        people[name] = [f'21255501{i:02d}']
    monkeypatch.setattr(photos, 'SIPS', '/nonexistent/sips')
    got = photos.load_photos(people)
    assert sorted(got) == ['Jpeg', 'Png']
    assert got['Jpeg'].startswith('data:image/jpeg') and got['Png'].startswith('data:image/png')
    assert b'secret' not in decode(got['Png'])[1] and struct.pack('>6I', 40, 1, 44, 1, 55, 1) not in decode(got['Jpeg'])[1]
    monkeypatch.undo()
    assert is_color(got['Jpeg'], RED) and is_color(got['Png'], BLUE)


def test_a_crashing_run_is_retried_one_file_at_a_time(book, tmp_path, monkeypatch):
    fake = tmp_path / 'sips'
    fake.write_text('#!/bin/sh\nn=0\nfor a in "$@"; do case "$a" in */0*) n=$((n+1));; esac; done\n'
                    '[ "$n" -gt 1 ] && kill -9 $$\nexec /usr/bin/sips "$@"\n')
    fake.chmod(0o755)
    for i, color in enumerate((RED, BLUE)):
        book.card('AB'[i], phones=[f'212555010{i}'], thumb=book.inline(jpeg(color, 500, 500)))
    monkeypatch.setattr(photos, 'SIPS', str(fake))
    got = photos.load_photos({'A': ['2125550100'], 'B': ['2125550101']})
    assert look(got['A'])[0] == look(got['B'])[0] == 320


@pytest.mark.parametrize('width', [100, 800])
def test_location_is_removed_and_rotation_kept(book, width):
    source = with_exif(jpeg(RED, width, width // 2), 6)
    source = source[:-2] + b'\xff\xd9' + b'trailing video with GPS'
    book.card('Ana', phones=['2125550101'], thumb=book.inline(source))
    data = decode(photos.load_photos({'Ana': ['2125550101']})['Ana'])[1]
    assert data.count(b'Exif\0\0') == 1 and data.endswith(b'\xff\xd9')
    assert data.index(b'Exif\0\0') < 40 and photos._exif_orientation(data[data.index(b'Exif\0\0') + 6:]) == 6
    for leftover in (b'\x88\x25', struct.pack('>II', 40, 1), b'Photoshop', b'http', b'trailing'):
        assert leftover not in data[:data.index(b'\xff\xda')] + data[-40:]


def test_upright_photos_carry_no_exif(book):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(with_exif(jpeg(RED), 1)))
    assert b'Exif' not in decode(photos.load_photos({'Ana': ['2125550101']})['Ana'])[1]


# ---------------------------------------------------------------- "Me" card

@pytest.mark.parametrize('column', ['ZME', 'ZCONTAINERWHERECONTACTISME'])
def test_my_photo(book, column):
    book.card('Ana', phones=['2125550101'], thumb=book.inline(jpeg(BLUE)))
    assert photos.load_my_photo() is None
    me = book.card('Me', phones=['2125550199'], thumb=book.inline(jpeg(RED)))
    if column == 'ZME':
        book.run('INSERT INTO ZABCDRECORD (ZME) VALUES (?)', (me,))
    else:
        book.run('UPDATE ZABCDRECORD SET ZCONTAINERWHERECONTACTISME = 9 WHERE Z_PK = ?', (me,))
    assert is_color(photos.load_my_photo(), RED)


# ---------------------------------------------------------------- group photos

@pytest.fixture
def chats(tmp_path, monkeypatch):
    folder = tmp_path / 'Messages'
    folder.mkdir()
    db = folder / 'chat.db'
    con = sqlite3.connect(str(db))
    con.executescript('CREATE TABLE chat (ROWID INTEGER PRIMARY KEY, properties BLOB);'
                      'CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY, guid TEXT, filename TEXT, created_date INTEGER);')
    monkeypatch.setenv('WRAPPED_DB', str(db))

    def add(rowid, properties=None, data=None, created=1, filename=None):
        """A chat with raw or dict properties; data becomes its photo file."""
        if data is not None:
            path = folder / f'photo{rowid}'
            path.write_bytes(data)
            filename = str(path)
        if filename:
            con.execute('INSERT INTO attachment (guid, filename, created_date) VALUES (?, ?, ?)',
                        (f'at_0_{rowid}', filename, created))
        if isinstance(properties, dict):
            properties = plistlib.dumps(properties, fmt=plistlib.FMT_BINARY)
        con.execute('INSERT INTO chat VALUES (?, ?)', (rowid, properties))
        con.commit()
    yield add
    con.close()


def test_group_photos(chats, capsys):
    chats(1, {'groupPhotoGuid': 'at_0_1', 'pv': 2}, jpeg(RED))
    chats(2, {'groupPhotoGuid': 'at_0_2'}, png(BLUE, 500, 500), created=5)
    chats(3, {'pv': 1})
    chats(4)
    chats(5, {'groupPhotoGuid': 'at_0_5'}, filename='~/Library/Messages/Attachments/gone/GroupPhotoImage')
    chats(6, {'groupPhotoGuid': 'at_0_unknown'})
    chats(7, b'bplist00 broken groupPhotoGuid')
    chats(8, {'groupPhotoGuid': 7})
    got = photos.load_group_photos({'Team': [1], 'Merged': [4, 1, 2, 3], 'None': [3, 4, 5, 6, 7, 8],
                                    'Unknown': [99], 'Odd': ['x'], 'Empty': None})
    assert list(got) == ['Team', 'Merged']
    assert is_color(got['Team'], RED) and is_color(got['Merged'], BLUE)      # the newest one wins
    assert look(got['Merged'])[0] == 320
    assert capsys.readouterr().out == ''


def test_group_properties_that_plistlib_rejects(chats):
    """Real rows hold dates before year 1, on which plistlib gives up."""
    marker = datetime(2024, 1, 2, 3, 4, 5)
    good = plistlib.dumps({'LSMD': marker, 'groupPhotoGuid': 'at_0_1', 'name': 'caf\u00e9 \U0001F98A',
                           **{f'key{i}': i for i in range(40)}}, fmt=plistlib.FMT_BINARY)
    date = struct.pack('>d', (marker - datetime(2001, 1, 1)).total_seconds())
    assert good.count(date) == 1
    bad = good.replace(date, struct.pack('>d', -64092211200.0))
    with pytest.raises(Exception):
        plistlib.loads(bad)
    chats(1, bad, jpeg(RED))
    assert list(photos.load_group_photos({'Team': [1]})) == ['Team']


def test_group_photo_beside_a_copied_database(chats, tmp_path):
    folder = tmp_path / 'Messages' / 'Attachments' / 'ab'
    folder.mkdir(parents=True)
    (folder / 'GroupPhotoImage').write_bytes(jpeg(GREEN))
    chats(1, plistlib.dumps({'groupPhotoGuid': 'at_0_1'}),                    # XML plist
          filename='~/Library/Messages/Attachments/ab/GroupPhotoImage')
    assert is_color(photos.load_group_photos({'Team': (1,)})['Team'], GREEN)


# ---------------------------------------------------------------- initials

@pytest.mark.parametrize('name, expected', [
    ('Ana Cruz', 'AC'), ('ana', 'A'), ('Ana Maria de la Cruz', 'AC'), ('Ana Cruz Jr.', 'AC'), ('JR', 'J'),
    ('Mom \U0001FAF6\U0001F3FD', 'M'), ('\U0001F98A Ana', 'A'), ('Ana (Work)', 'A'), ('(Work)', 'W'),
    ("O'Brien", 'O'), ('\u00e9lodie Durand', '\u00c9D'), ('E\u0301lodie', '\u00c9'), ('\u00dfa', '\u00df'),
    ('Ana, Ben, Cy + 4 more', 'AB'), ('Ana & Ben', 'AB'), ('Team 7', 'T7'), ('2 Fast', '2F'),
    ('Unsaved \u00b71234', '34'), ('Unsaved \u00b71234 (2)', '34'), ('Unsaved email', '@'), ('Unsaved email (2)', '@'),
    ('Unsaved', '?'), ('+1 (212) 555-0123', '23'), ('(212) 555-0123', '23'), ('ana.b@example.com', 'A'),
    ('\u738b\u5c0f\u660e', '\u738b'), ('\u5c71\u7530 \u592a\u90ce', '\u5c71\u592a'),
    ('\u0410\u043d\u043d\u0430 \u0411\u0435\u043b\u043e\u0432\u0430', '\u0410\u0411'),
    ('\u0645\u062d\u0645\u062f \u0639\u0644\u064a', '\u0645'), ('\u0905\u092e\u093f\u0924 \u0936\u093e\u0939', '\u0905\u0936'),
    ('\U0001F98A', '\U0001F98A'), ('\U0001F98A\U0001F43B', '\U0001F98A'), ('\u2764\ufe0f', '\u2764\ufe0f'),
    ('\U0001F1EB\U0001F1F7\U0001F1EA\U0001F1F8', '\U0001F1EB\U0001F1F7'), ('\U0001F44B\U0001F3FD', '\U0001F44B\U0001F3FD'),
    ('\U0001F469\u200d\U0001F469\u200d\U0001F467', '\U0001F469\u200d\U0001F469\u200d\U0001F467'),
    ('', '?'), ('   ', '?'), ('.....', '?'), ('\u200b', '?'), (None, '?'), (float('nan'), '?'), (5, '?'),
])
def test_initials(name, expected):
    assert photos.initials(name) == expected
