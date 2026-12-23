"""An invented Mac for the self test: python3 test/make_mac.py FAKEMAC_PY OUT_DIR [--extra N] [--long] [--one] [--steady]

Writes the invented history and its right answers with fakemac.py, then puts chat.db in the state a real one is in:
write-ahead mode, with the newest messages only in chat.db-wal. A reader that forgets that file gets wrong totals.
--extra N adds N short messages with a kilobyte of other data each, as in a real history: 860000 make 1.3 GB.
--long gives them 2,800 characters of text each instead, which no real history has: to see how the app gives up.
--one leaves a single message.
--steady: another history, in which one person was number one in every month.
Every group chat gets a picture, as a file under Attachments. One of these files is missing, as when it is in iCloud only.
Prints the time zone and the moment the invented Mac thinks it is.
"""
import argparse, importlib.util, json, os, plistlib, shutil, sqlite3, struct, subprocess, sys, zlib
from pathlib import Path

p = argparse.ArgumentParser(); p.add_argument('fakemac'); p.add_argument('out', type=Path); p.add_argument('--extra', type=int, default=0); p.add_argument('--long', action='store_true'); p.add_argument('--one', action='store_true'); p.add_argument('--steady', action='store_true')
a = p.parse_args()
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('fakemac', a.fakemac)
fakemac = sys.modules['fakemac'] = importlib.util.module_from_spec(spec); spec.loader.exec_module(fakemac)
shutil.rmtree(a.out, ignore_errors=True)
zone = 'America/Chicago'
if a.steady:
    mac = fakemac.FakeMac(tz=zone); ana, ben = mac.saved('Ana', 'Castellan', '+12025550101'), mac.saved('Ben', 'Okoro', '+12025550102')
    often, rarely = mac.direct(ana), mac.direct(ben)
    for month in range(1, mac.now.month + 1):
        for i in range(24): mac.send(often, (fakemac.ME, ana)[i % 2], mac.local(mac.now.year, month, 1 + i // 3, 9 + i % 3), 'see you at the lake')
        mac.send(rarely, (ben, fakemac.ME)[month % 2], mac.local(mac.now.year, month, 3, 15), 'good morning')
else:
    mac = fakemac.demo(zone, 'modern', 2026)
paths = mac.write(a.out)
answers = {'all': mac.expected()}
answers.update({y: mac.expected(int(y)) for y in answers['all']['years']})
for v in answers.values():
    v.pop('ids')

db = paths['db']; live = db.with_name('live.db'); db.rename(live)
c = sqlite3.connect(live)

def picture(n):      # 96x64, one colour above another
    rows = b''.join(b'\0' + bytes((60 + 37 * n % 190, 220 - 53 * n % 190, 90 + 71 * n % 160) if y < 32 else (30, 30, 40)) * 96 for y in range(64))
    part = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', 96, 64, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(rows)) + part(b'IEND', b'')
groups = c.execute('SELECT ROWID FROM chat JOIN chat_message_join ON chat_id = ROWID WHERE style = 43 GROUP BY 1 ORDER BY COUNT(*) DESC').fetchall()
for n, (chat,) in enumerate(groups):
    guid, place = f'at_0_GROUP-{n}', f'Attachments/{n:02x}/{n % 16:02d}/at_0_GROUP-{n}/GroupPhotoImage'
    c.execute('UPDATE chat SET properties = ? WHERE ROWID = ?', (plistlib.dumps({'groupPhotoGuid': guid}, fmt=plistlib.FMT_BINARY), chat))
    c.execute('INSERT INTO attachment (guid, filename, created_date) VALUES (?, ?, ?)', (guid, f'~/Library/Messages/{place}', n))
    if n != 1:
        file = db.parent / place; file.parent.mkdir(parents=True); file.write_bytes(picture(n))
if a.one:
    # The newest one a friend wrote. A single text nobody ever answered would not count as a conversation.
    c.execute("""DELETE FROM message WHERE ROWID NOT IN (SELECT m.ROWID FROM message m JOIN chat_message_join ON message_id = m.ROWID WHERE chat_id = 1 AND is_from_me = 0
        AND m.text IS NOT NULL AND item_type = 0 AND associated_message_type = 0 ORDER BY m.date DESC LIMIT 1)""")
    answers = {y: {'total': 1} for y in (str(mac.now.year), 'all')}
if a.extra:
    c.execute('PRAGMA journal_mode=OFF'); c.execute('PRAGMA synchronous=OFF'); c.execute('PRAGMA cache_size=-500000')
    # Copies of one ordinary message each way in the busiest one-on-one chat, each six seconds before the one before it
    chat = c.execute('SELECT chat_id FROM chat_message_join JOIN chat ON chat.ROWID = chat_id AND style = 45 GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1').fetchone()[0]
    model = [c.execute("""SELECT m.ROWID FROM message m JOIN chat_message_join j ON j.message_id = m.ROWID WHERE j.chat_id = ? AND m.is_from_me = ?
        AND m.item_type = 0 AND m.associated_message_type = 0 AND m.text IS NOT NULL AND m.service = 'iMessage' LIMIT 1""", (chat, mine)).fetchone()[0] for mine in (0, 1)]
    cols = ', '.join(r[1] for r in c.execute('PRAGMA table_info(message)') if r[1] not in ('ROWID', 'guid', 'date', 'text', 'attributedBody', 'payload_data'))
    top, start = c.execute('SELECT MAX(ROWID), (SELECT MIN(date) FROM message WHERE date > 3e17) FROM message').fetchone()      # some have no date
    words = 'and then the ferry left without us so we walked home along the water in the rain talking about nothing much at all'.split()
    say = lambda i: f'number {i} ' + ' '.join(words) * 25 if a.long else ' '.join(words[(i * k) % 23] for k in range(1, 3 + i % 11))
    c.executemany(f'INSERT INTO message (ROWID, guid, date, text, attributedBody, payload_data, {cols}) SELECT ?, ?, ?, NULL, ?, zeroblob(?), {cols} FROM message WHERE ROWID = ?',
                  ((top + i, f'extra-{i}', start - i * 6 * 10**9, fakemac.typedstream(say(i)), 0 if a.long else 950, model[i % 2]) for i in range(1, a.extra + 1)))
    c.executemany('INSERT INTO chat_message_join (chat_id, message_id, message_date) VALUES (?,?,0)', ((chat, top + i) for i in range(1, a.extra + 1)))
    was, mine = answers['all'], (a.extra + 1) // 2
    more = lambda d: {'total': d['total'] + a.extra, 'sent': d['sent'] + mine, 'received': d['received'] + a.extra - mine}
    answers['all'] = {**more(was), 'group': was['group'], 'direct': {**was['direct'], **more(was['direct'])}}      # only what stays easy to say
c.commit()
assert c.execute('PRAGMA journal_mode=WAL').fetchone() == ('wal',); c.execute('PRAGMA wal_autocheckpoint=0')
# Take the newest messages out, fold that into chat.db, and put them back: now they are only in the -wal file
c.execute('CREATE TEMP TABLE newest AS SELECT * FROM message ORDER BY ROWID DESC LIMIT ?', (0 if a.one else 300,))
c.execute('DELETE FROM message WHERE ROWID IN (SELECT ROWID FROM newest)'); c.commit()
c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall()
c.execute('INSERT INTO message SELECT * FROM newest'); c.commit()
for end in ('', '-wal', '-shm'):
    subprocess.run(['cp', '-c', f'{live}{end}', f'{db}{end}'], check=True)      # as they are while Messages is running
c.close()
for f in live.parent.glob('live.db*'):
    f.unlink()
(a.out / 'expected.json').write_text(json.dumps(answers, ensure_ascii=False, indent=1))
sizes = {e: os.path.getsize(f'{db}{e}') for e in ('', '-wal')}
print(f'{zone} {mac.now.isoformat()}')
print(f"invented Mac: {answers['all']['total']} messages count, chat.db {sizes[''] / 1e6:.0f} MB, -wal {sizes['-wal'] / 1e6:.1f} MB", file=sys.stderr)
