"""Nothing private leaves the Mac, and nothing private is in the repository."""
import ast
import getpass
import hashlib
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import GUARD, REAL_HOME, ROOT, demo_home, named_run, run_main
from fakemac import ME, FakeMac


def tracked_files():
    """Files git knows or would add; without git (a ZIP download) everything but the ignored folders."""
    try:
        p = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if p.returncode == 0 and p.stdout:
            return [ROOT / n for n in p.stdout.decode("utf-8").split("\0") if n and (ROOT / n).is_file()]
    except OSError:
        pass
    skip = {"venv", ".venv", "output", "__pycache__", ".git", ".pytest_cache", "build", "build-test", "cache"}
    return [f for f in ROOT.rglob("*") if f.is_file() and not skip & set(f.relative_to(ROOT).parts)]


def texts():
    for f in tracked_files():
        data = f.read_bytes()
        if b"\0" not in data[:4096]:
            yield f.relative_to(ROOT).as_posix(), data.decode("utf-8", "replace")


PHONE = re.compile(r"(?<![\w.#-])(?:\+\d[\d ().-]{7,17}\d|\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4})(?![\w-])")
# Fiction and documentation numbers: US/Canada 555-01xx and area code 555; UK 07700 900xxx; the drama
# ranges of Australia, France, Germany and Sweden; all nines; and 555-01xx behind a Russian prefix
FICTION = re.compile(r"1?\d{3}55501\d\d|1?555\d{7}|(?:44)?0?7700900\d{3}|1?7700900\d{3}|61491570\d{3}|336399800\d\d|49171392\d{4,5}|467017406\d\d|4?7?9{8}|[78]\d{3}55501\d\d")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*[A-Za-z]")
EMAIL_OK = re.compile(r"@(?:[\w-]+\.)*example\.(?:com|org|net)$|^noreply@|^git@|@\dx\.|@(?:users\.noreply\.)?github\.com$", re.I)


def test_no_phone_numbers_or_addresses_in_the_repository():
    found = []
    for name, text in texts():
        for m in PHONE.finditer(text):
            digits = re.sub(r"\D", "", m.group())
            if 9 <= len(digits) <= 15 and not FICTION.fullmatch(digits):
                found.append("%s: phone number" % name)
        found += ["%s: email address" % name for m in EMAIL.finditer(text) if not EMAIL_OK.search(m.group())]
    assert not found, sorted(set(found))


def test_no_traces_of_the_person_who_wrote_it():
    user = getpass.getuser().lower()
    generic = {"root", "runner", "user", "admin", "test", "mac", "guest", "me", "home", "build"}
    found = []
    for name, text in texts():
        for m in re.finditer(r"/Users/([\w.-]+)", text):
            if m.group(1).lower() not in {"you", "yourname", "name", "me", "username", "shared"}:
                found.append("%s: a home folder" % name)
        if len(user) > 3 and user not in generic and re.search(r"(?<![\w/])%s(?!\w)" % re.escape(user), text, re.I):
            found.append("%s: the user name of this Mac" % name)
        if re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bAKIA[0-9A-Z]{16}\b", text):
            found.append("%s: a secret key" % name)
    assert not found, sorted(set(found))


def test_no_generated_or_private_files_in_the_repository():
    bad = re.compile(r"(^|/)(output|data|venv)/|\.(db|abcddb|parquet|pkl|sqlite)$|(^|/)wrapped[_\w]*\.html$|contacts(_overrides)?\.json$|\.env$")
    assert not [n for n in (f.relative_to(ROOT).as_posix() for f in tracked_files()) if bad.search(n)]


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="not a git checkout")
def test_git_ignores_what_the_program_writes():
    for path in ("output/wrapped.html", "output/data/messages.parquet", "contacts_overrides.json", "venv/bin/python", "wrapped_2026.html"):
        assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", path]).returncode == 0, path


def test_no_home_town_in_the_code():
    """No time zone or country of one particular user as a default."""
    for name, text in texts():
        if name.endswith(".py") and not name.startswith("tests/"):
            assert "America/New_York" not in text, name


# -- the safety net itself ---------------------------------------------------------------------------------

@pytest.mark.parametrize("attempt,kind", [
    ("import sqlite3; sqlite3.connect('file:{home}/Library/Messages/chat.db?mode=ro', uri=True)", "PRIVATE"),
    ("open('{home}/Library/Messages/chat.db', 'rb')", "PRIVATE"),
    ("import os; list(os.scandir('{home}/Library/Application Support/AddressBook'))", "PRIVATE"),
    ("import socket; socket.create_connection(('example.com', 80), 1)", "NETWORK"),
    ("import urllib.request; urllib.request.urlopen('http://192.0.2.1/', timeout=1)", "NETWORK"),
])
def test_the_guard_stops_what_tests_must_never_do(tmp_path, attempt, kind):
    """It refuses before anything is opened, so this does not touch the real files either."""
    log = tmp_path / "log"
    p = subprocess.run([sys.executable, "-c", attempt.replace("{home}", REAL_HOME)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(GUARD), "FAKEMAC_LOG": str(log), "FAKEMAC_REAL_HOME": REAL_HOME})
    assert p.returncode != 0
    assert log.read_text(encoding="utf-8").startswith(kind)


# -- the network -------------------------------------------------------------------------------------------

@pytest.mark.runs("demo_all", "demo_2026")
def test_a_run_never_touches_the_network(ran):
    for name in ("demo_all", "demo_2026"):
        run = ran[name].ok()
        assert not run.logged("NETWORK")
        assert not run.logged("PRIVATE")


@pytest.mark.skipif(not os.access("/usr/bin/sandbox-exec", os.X_OK), reason="needs sandbox-exec")
@pytest.mark.background
def test_a_run_with_the_network_switched_off_by_macos(tmp_path):
    """The same promise enforced by the system, for code that goes around Python."""
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101")
    c = m.direct(ana)
    for i in range(12):
        m.send(c, (ME, ana)[i % 2], m.local(2026, 4, 1 + i), "plain words here")
    rules = '(version 1)(allow default)(deny network*)(deny file-read* (subpath "%s/Library/Messages"))' % REAL_HOME
    run = run_main(tmp_path, mac=m, prefix=("/usr/bin/sandbox-exec", "-p", rules))
    if "sandbox_apply" in run.err:
        pytest.skip("already inside a sandbox")
    assert run.ok().stats["total_messages"] == 12


@named_run
def no_nltk_data(folder):
    """A fresh Mac: the word list for sentiment is not there and the download fails."""
    empty = folder / "empty"
    empty.mkdir(parents=True)
    return run_main(folder, home=demo_home(), env={"NLTK_DATA": str(empty)})


@pytest.mark.runs("no_nltk_data", "demo_all")
def test_missing_word_lists_only_cost_the_sentiment(ran):
    run = ran["no_nltk_data"].ok()
    assert run.stats == ran["demo_all"].ok().stats
    assert len(run.html) > 10000


REMOTE = re.compile(r"""(?:src|href|poster|data|action)\s*=\s*["']?\s*(?:https?:)?//(?!www\.w3\.org)[^"'\s>]+|@import\s+(?:url\()?["']?(?:https?:)?//"""
                    r"""|url\(\s*["']?(?:https?:)?//|\b(?:fetch|importScripts|EventSource|WebSocket|sendBeacon)\(\s*["'`](?:https?:|wss?:)?//""", re.I)


@pytest.mark.runs("demo_all", "demo_2026")
def test_the_report_loads_nothing_from_the_internet(ran):
    for name in ("demo_all", "demo_2026"):
        run = ran[name].ok()
        for page in run.output.glob("*.html"):
            html = page.read_text(encoding="utf-8")
            remote = [m for m in REMOTE.findall(html) if 'href="https://' not in m]
            assert not remote, (page.name, remote[:5])


@pytest.mark.runs("demo_all")
def test_the_report_shows_no_numbers_or_addresses(ran):
    """Reports get shared as screenshots: strangers' numbers and emails never appear in them."""
    run = ran["demo_all"].ok()
    page = re.sub(r"<script.*?</script>|<style.*?</style>", "", run.html, flags=re.S)
    handles = [h for h, _ in run.mac._handles if len(h) > 6 and not h.startswith("urn")]
    digits = re.sub(r"[ ().-]", "", page)
    assert not [h for h in handles if h in page or (h.startswith("+") and h.lstrip("+") in digits)]


# -- the source database -------------------------------------------------------------------------------------

@pytest.mark.background
def test_the_messages_database_is_never_changed(tmp_path):
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101")
    c = m.direct(ana)
    for i in range(12):
        m.send(c, (ME, ana)[i % 2], m.local(2026, 4, 1 + i), "plain words here")
    paths = m.write(tmp_path / "home")
    files = [paths["db"], paths["address_book"] / "AddressBook-v22.abcddb"]
    before = [(hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_mtime_ns) for f in files]
    run_main(tmp_path, home=tmp_path / "home", mac=m).ok()
    assert [(hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_mtime_ns) for f in files] == before
    assert [p.name for p in paths["db"].parent.iterdir()] == ["chat.db"]


def plain_connects(text):
    """The lines where sqlite3.connect gets a plain path, which could write, instead of a read-only address."""
    return [node.lineno for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "connect" and getattr(node.func.value, "id", "") == "sqlite3" and not any(k.arg == "uri" for k in node.keywords)]


def test_databases_are_only_opened_read_only():
    """Every sqlite3.connect in the product goes through a read-only address. (The tests write their invented Macs.)"""
    for name, text in texts():
        if not name.endswith(".py") or name.startswith(("tests/", "mac/test/")):
            continue
        try:
            found = plain_connects(text)
        except SyntaxError:                     # too new for this Python: test_compatibility reports that
            continue
        assert not found, "%s: line %s" % (name, found)
