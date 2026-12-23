"""python test/make_vcf.py ADDRESSBOOK_DIR OUT.vcf [all]: an invented address book the way Contacts exports it, with drawn photos
for two thirds of the people, or for all of them."""
import base64, sqlite3, struct, sys, zlib
from pathlib import Path
def png(rgb, n=640):
    row = b'\0' + bytes(rgb) * n
    chunk = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(row * n)) + chunk(b'IEND', b'')
out, i = [], 0
for f in sorted(Path(sys.argv[1]).rglob('*.abcddb')):
    c = sqlite3.connect(f'file:{f}?mode=ro&immutable=1', uri=True)
    for pk, a, b, nick, org in c.execute('SELECT Z_PK, ZFIRSTNAME, ZLASTNAME, ZNICKNAME, ZORGANIZATION FROM ZABCDRECORD ORDER BY Z_PK'):
        tel = [r[0] for r in c.execute('SELECT ZFULLNUMBER FROM ZABCDPHONENUMBER WHERE ZOWNER = ?', (pk,))]
        mail = [r[0] for r in c.execute('SELECT ZADDRESS FROM ZABCDEMAILADDRESS WHERE ZOWNER = ?', (pk,))]
        if not (tel or mail): continue
        i += 1; esc = lambda s: (s or '').replace('\\', '\\\\').replace(',', '\\,').replace(';', '\\;')
        lines = ['BEGIN:VCARD', 'VERSION:3.0', 'PRODID:-//Apple Inc.//macOS 27.0//EN', f'N:{esc(b)};{esc(a)};;;', f'FN:{esc(" ".join(filter(None, (a, b))) or nick or org)}']
        if nick: lines.append('NICKNAME:' + esc(nick))
        if org: lines.append(f'ORG:{esc(org)};')
        lines += [f'EMAIL;type=INTERNET;type=HOME;type=pref:{m}' for m in mail] + [f'TEL;type=CELL;type=VOICE;type=pref:{t}' if k % 2 == 0 else f'item{k}.TEL:{t}' for k, t in enumerate(tel)]
        if i % 3 or 'all' in sys.argv: lines.append('PHOTO;ENCODING=b;TYPE=PNG:' + base64.b64encode(png((40 * i % 256, 90 * i % 256, 200 - 30 * i % 200))).decode())
        for l in lines + ['END:VCARD']: out.append(l[:75] + ''.join('\r\n ' + l[k:k + 74] for k in range(75, len(l), 74)))
Path(sys.argv[2]).write_bytes(('\r\n'.join(out) + '\r\n').encode()); print(i, 'cards')
