#!/usr/bin/env python3
"""Build the app's engine: python3.14 build.py [--out DIR] [--cache DIR] [--fat]

Downloads Pyodide and a few Python packages once (pinned, checked against their SHA-256), leaves out what
the story does not use, compiles the rest and packs the project's own code beside it: the code of this
repository with the changes in app.patch. DIR/code keeps that code readable, for tests.
Needs Python 3.14, the version inside this Pyodide, because compiled files only fit their own version.
"""
import argparse
import base64
import gzip
import hashlib
import importlib.util
import io
import json
import marshal
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import types
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PYODIDE = '314.0.8'
CDN = f'https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/'
NPM = f'https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz'
FILES = {       # name -> (address, sha256)
    'pyodide.tgz': (NPM, '9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb'),
    'numpy.whl': (CDN + 'numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl',
                  'a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf'),
    'pandas.whl': (CDN + 'pandas-3.0.2-cp314-cp314-pyemscripten_2026_0_wasm32.whl',
                   '45ff57772cc2f366a8582c7d3097cc4e6676342ecd5a3c08184a43462d5a02ae'),
    'dateutil.whl': (CDN + 'python_dateutil-2.9.0.post0-py2.py3-none-any.whl',
                     '9b13365edf9c188f570baf9c540bbb3029ada2a2dacb9694b3659941693ee9e5'),
    'six.whl': (CDN + 'six-1.17.0-py2.py3-none-any.whl',
                '228c50f73aa7addf2c2ccf2979c256802a59ab69cad8152b31b9443cc8140f42'),
    'tzdata.whl': (CDN + 'tzdata-2025.3-py2.py3-none-any.whl',
                   '9ce669f4f075843c7ff6a3f3dc306ebafa504717ec7beb6aa2233693722ddcfc'),
    'emoji.whl': ('https://files.pythonhosted.org/packages/fd/8a/75e3177f374877b19dd3112820b071836ad1100f9f58424630b4783519bc/emoji-2.16.0-py3-none-any.whl',
                  'c4230d80640def9071599ff56b1b5950fe13a2a94c0da98c5deab12431b24330'),
}
WORDS = Path('/usr/share/dict/words')       # Webster's 1934 list (public domain); the Mac command reads the same file

# Never used by the story. The self test runs every step on the result, so a piece that is missing shows up there.
LEAVE_OUT = re.compile(r"""^(
    numpy/(f2py|testing|_pyinstaller|distutils|polynomial|typing/tests|_core/(include|lib|tests)|random/lib|core)/
  | numpy/.*(\.a|\.h|\.pxd|\.pyi|\.c|\.ini|\.pyx\.in)$ | numpy/.*/tests?/ | numpy/linalg/lapack_lite\.
  | pandas/(tests|core/_numba/kernels|plotting/_matplotlib|io/formats/templates)/ | pandas/.*\.(pyi|tpl|css|pxd|toml|build)$
  | pandas/_libs/sas\. | pandas/io/sas/sas7bdat | pandas/io/formats/(style|excel|css|latex|xml)
  | dateutil/zoneinfo/dateutil-zoneinfo\.tar\.gz | dateutil/tz/win\.py
  | tzdata/zoneinfo/(tzdata\.zi|.*\.tab|leapseconds)$ | tzdata/zones$
  | emoji/unicode_codes/emoji_..\.json
  | [^/]+\.dist-info/(?!METADATA)
  | (ensurepip|idlelib|tkinter|turtledemo|pydoc_data|_pyrepl|unittest|wsgiref|xmlrpc|xml/(dom|etree|sax)|curses|lib2to3|venv|test
     |multiprocessing|sqlite3/test|tomllib)/ | asyncio/(windows|proactor)\w*\.py
  | encodings/(?!(__init__|aliases|utf_\w+|latin_1|ascii|cp437|cp1252|idna|punycode|raw_unicode_escape|unicode_escape|charmap
                  |base64_codec|hex_codec)\.py)
  | (pdb|bdb|cmd|doctest|pydoc|turtle|imaplib|mailbox|smtplib|ftplib|poplib|nntplib|cProfile|profile|pstats|trace|timeit
     |webbrowser|antigravity|this|_pyio|_pydatetime|pickletools|optparse|modulefinder|wave|compileall|socketserver|symtable
     |fileinput|difflib)\.py$
)""", re.X)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fetch(name, cache):
    url, want = FILES[name]
    path = cache / f'{PYODIDE}-{name}'
    if not path.exists():
        print('downloading', url)
        with urllib.request.urlopen(url) as r:
            data = r.read()
        if want and sha(data) != want:
            sys.exit(f'{url} is not the file this script expects')
        path.write_bytes(data)
    data = path.read_bytes()
    if want and sha(data) != want:
        sys.exit(f'{path} is damaged: delete it and run this again')
    return data


def compiled(source, name):
    """A .pyc without docstrings and asserts that Python loads without looking for the source."""
    code = compile(source, name, 'exec', dont_inherit=True, optimize=2)
    return importlib.util.MAGIC_NUMBER + (1).to_bytes(4, 'little') + importlib.util.source_hash(source) + marshal.dumps(code)


def pack(entries, slim=True):
    """A zip of {name: bytes}, always the same bytes for the same content."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(entries):
            data = entries[name]
            if slim and LEAVE_OUT.match(name):
                continue
            if slim and name.endswith('.py'):
                data, name = compiled(data, name), name + 'c'
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, data)
    return out.getvalue()


def unzip(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith('/')}


def patched_code(out):
    """A copy of the project's code with the changes the app needs. They must fit exactly: no guessing where a change belongs."""
    for folder in ('.', 'analysis', 'story'):
        (out / folder).mkdir(parents=True, exist_ok=True)
        for f in (REPO / folder).glob('*.py'):
            shutil.copy(f, out / folder)
    p = subprocess.run(['patch', '-s', '-N', '-F0', '-p1', '-d', str(out), '-i', str(HERE / 'app.patch')], stdin=subprocess.DEVNULL)
    if p.returncode:
        sys.exit('app.patch no longer fits the code of this repository: see "The changes" in mac/README.md')


def project_code(root):
    """The project's own modules: the same files the Terminal version runs."""
    top = ['config', 'contacts', 'database', 'extract', 'main', 'photos', 'report', 'vcard', 'visualize', 'webstory']
    paths = [root / f'{m}.py' for m in top] + sorted((root / 'analysis').glob('*.py')) + sorted((root / 'story').glob('*.py'))
    return {str(p.relative_to(root)): p.read_bytes() for p in paths}


def word_list():
    """The word list with each word's shared beginning replaced by its length ('0' + n), a quarter smaller packed.
    worker.js writes it back out where a Mac has it."""
    out, before = [], ''
    for word in WORDS.read_text(encoding='utf-8').split('\n'):
        same = len(os.path.commonprefix([before[:60], word]))
        out.append(chr(48 + same) + word[same:])
        before = word
    return '\n'.join(out).encode()


def licenses(packages):
    """Everybody else's code in the site, with its licence, as those licences ask."""
    parts = [f'Pyodide {PYODIDE}: Mozilla Public License 2.0, source at https://github.com/pyodide/pyodide/tree/{PYODIDE}\n'
             'Python 3.14: PSF License, https://docs.python.org/3/license.html\n'
             'words: Webster\'s Second International Dictionary (1934), public domain, from FreeBSD and macOS\n']
    for name in sorted(packages):
        if re.search(r'\.dist-info/(.*/)?(licen[cs]e|copying|notice)[^/]*$', name, re.I):
            parts.append(f'\n{"=" * 100}\n{name.split(".dist-info")[0]}: {name.split("/")[-1]}\n\n{packages[name].decode("utf-8", "replace")}')
    return ''.join(parts).encode()


def script_hashes(root):
    """CSP hashes of the story page's scripts. They are constant, so no other inline script can ever run."""
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    os.environ['WRAPPED_OUTPUT_DIR'] = tempfile.mkdtemp()   # config.py makes this folder
    for name in ('pandas', 'numpy'):                        # imported by the modules, not needed for their text
        sys.modules.setdefault(name, types.ModuleType(name))
    from story import shell
    pieces = [shell.JS] + [getattr(m, 'JS', '') for m in shell._load_modules(False)]
    scripts = ["document.documentElement.className='js'"] + [shell._inline(p, 'script') for p in pieces if p.strip()]
    return ["'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in scripts]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, default=HERE / 'dist')
    p.add_argument('--cache', type=Path, default=HERE / 'cache/build')
    p.add_argument('--fat', action='store_true', help='leave nothing out and compile nothing, to compare')
    a = p.parse_args()
    if sys.version_info[:2] != (3, 14):
        sys.exit('Run this with Python 3.14')
    a.cache.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(a.out, ignore_errors=True)
    code = a.out / 'code'
    patched_code(code)

    with tarfile.open(fileobj=io.BytesIO(fetch('pyodide.tgz', a.cache))) as t:
        engine = {n: t.extractfile(f'package/{n}').read() for n in
                  ('pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json')}
    lock = json.loads(engine['pyodide-lock.json'])
    lock['packages'] = {}                                   # nothing is ever installed at run time
    packages = {}
    for name in ('numpy.whl', 'pandas.whl', 'dateutil.whl', 'six.whl', 'tzdata.whl', 'emoji.whl'):
        packages.update(unzip(fetch(name, a.cache)))

    slim = not a.fat
    out = {
        'pyodide.mjs': re.sub(rb'\n//# sourceMappingURL=.*', b'', engine['pyodide.mjs']),
        'pyodide.asm.mjs': engine['pyodide.asm.mjs'],
        'pyodide.asm.wasm': engine['pyodide.asm.wasm'],
        'pyodide-lock.json': json.dumps(lock).encode(),
        'python_stdlib.zip': pack(unzip(engine['python_stdlib.zip'])) if slim else engine['python_stdlib.zip'],
        'packages.zip': pack(packages, slim),
        'app.zip': pack(project_code(code), slim),
        'words.zip': pack({'words': word_list()}, slim),
        'worker.js': (HERE / 'src/worker.js').read_bytes(),
    }
    sizes = {n: len(gzip.compress(d, 9)) if not n.endswith('.zip') else len(d) for n, d in out.items()}
    version = sha(b''.join(out[n] for n in sorted(out)))[:12]
    out['manifest.json'] = json.dumps({'version': version, 'packages': ['packages.zip'],
                                       'assets': {n: len(data) for n, data in out.items()}}).encode()
    out['policy.txt'] = ' '.join(script_hashes(code)).encode()      # for web/index.html, see build.sh
    out['LICENSES.txt'] = licenses(packages)
    for name, data in out.items():
        (a.out / name).write_bytes(data)
    for n, size in sorted(sizes.items(), key=lambda kv: -kv[1]):
        print(f'{size / 1e6:7.2f} MB  {n}')
    print(f'{sum(sizes.values()) / 1e6:7.2f} MB  packed ({"slim" if slim else "fat"} build, version {version})')


if __name__ == '__main__':
    main()
