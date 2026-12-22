"""Shared fixtures: invented Macs, and a way to run main.py on them.

The suite never sees the real machine: HOME points to an empty folder before any product module is
imported, and tests/guard refuses the real Messages and Contacts files and all network use, in this
process and in every process it starts.

Runs of main.py take a few seconds each, so they happen side by side in the background, started as
soon as the tests are collected:
- @pytest.mark.runs("name") + the `ran` fixture: a run that several tests read, see named_run.
- @pytest.mark.background: a whole test that is mostly waiting for its own run. It may use tmp_path
  and parameters, but no other fixtures.
"""
import json
import os
import pwd
import subprocess
import sys
import tempfile
import threading
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
GUARD = TESTS / "guard"
REAL_HOME = pwd.getpwuid(os.getuid()).pw_dir

# -- this process: an empty home, no network, no real data -----------------------------------------
_sandbox = tempfile.TemporaryDirectory(prefix="wrapped-tests-")
SANDBOX = Path(_sandbox.name).resolve()
for _name in [k for k in os.environ if k.startswith(("WRAPPED_", "FAKEMAC_"))]:
    del os.environ[_name]
(SANDBOX / "home").mkdir()
os.environ.update(
    HOME=str(SANDBOX / "home"),
    WRAPPED_DB=str(SANDBOX / "home/no-chat.db"),
    WRAPPED_ADDRESSBOOK=str(SANDBOX / "home/no-address-book"),
    WRAPPED_OUTPUT_DIR=str(SANDBOX / "home/output"),
    WRAPPED_CONTACT_OVERRIDES=str(SANDBOX / "home/no-overrides.json"),
    WRAPPED_TIMEZONE="America/Chicago",
    FAKEMAC_REAL_HOME=REAL_HOME,
    FAKEMAC_LOG=str(SANDBOX / "guard.log"),
)
sys.path[:0] = [str(ROOT), str(TESTS)]
if "sitecustomize" not in sys.modules or Path(getattr(sys.modules["sitecustomize"], "__file__", "") or "").parent != GUARD:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("fakemac_guard", GUARD / "sitecustomize.py")
    _guard = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_guard)

import fakemac  # noqa: E402


# A few words are enough: the tests check that sentiment is used, not VADER's own scores
LEXICON = {"love": 3.2, "loved": 2.9, "excellent": 2.7, "wonderful": 2.7, "happy": 2.7, "good": 1.9, "nice": 1.8,
           "sad": -2.1, "terrible": -2.1, "badly": -2.1, "hard": -0.4, "party": 1.7}


def write_nltk_data(folder):
    """The one NLTK file the product needs, made by hand so that the tests need no download."""
    text = "\n".join("%s\t%s\t0.5\t[%d]" % (w, v, round(v)) for w, v in LEXICON.items())
    target = Path(folder) / "sentiment"
    (target / "vader_lexicon").mkdir(parents=True, exist_ok=True)
    (target / "vader_lexicon/vader_lexicon.txt").write_text(text, encoding="utf-8")
    with zipfile.ZipFile(target / "vader_lexicon.zip", "w") as z:
        z.writestr("vader_lexicon/vader_lexicon.txt", text)
    return Path(folder)


NLTK_DATA = write_nltk_data(SANDBOX / "nltk_data")
os.environ["NLTK_DATA"] = str(NLTK_DATA)

# `open` and `osascript` that open nothing
BIN = SANDBOX / "bin"
BIN.mkdir()
for _name in ("open", "osascript"):
    (BIN / _name).write_text('#!/bin/sh\nprintf "OPEN\\t%s\\n" "$*" >> "$FAKEMAC_LOG"\n')
    (BIN / _name).chmod(0o755)


class Result:
    """What one run left behind."""

    def __init__(self, process, output, log, mac, year):
        self.code, self.out, self.err = process.returncode, process.stdout, process.stderr
        self.said = self.out + "\n" + self.err
        self.output, self.mac, self.year = output, mac, year
        self.log = [line.split("\t", 1) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    def logged(self, kind):
        return [detail for k, detail in self.log if k == kind]

    @property
    def expected(self):
        if not hasattr(self, "_expected"):
            self._expected = self.mac.expected(self.year)
        return self._expected

    @property
    def stats(self):
        name = "stats_%d.json" % self.year if self.year else "stats.json"
        return json.loads((self.output / "data" / name).read_text(encoding="utf-8"))

    @property
    def report(self):
        return self.output / ("wrapped_%d.html" % self.year if self.year else "wrapped.html")

    @property
    def html(self):
        return self.report.read_text(encoding="utf-8")

    @property
    def messages(self):
        if not hasattr(self, "_messages"):
            import pandas as pd
            self._messages = pd.read_parquet(self.output / "data/messages.parquet")
        return self._messages

    @property
    def inputs(self):
        """The keyword arguments main.py gave to report.generate_report."""
        if not hasattr(self, "_inputs"):
            import pickle
            self._inputs = pickle.loads((self.output / "inputs.pkl").read_bytes())
        return self._inputs

    def ok(self):
        assert self.code == 0, "exit %s\n%s\n%s" % (self.code, self.out[-3000:], self.err[-3000:])
        assert "Traceback" not in self.said, self.said[-3000:]
        return self


def run_main(folder, *args, mac=None, home=None, year=None, env=None, drop_env=(), script="main.py", python=None,
             prefix=(), timeout=150):
    """Run `python main.py *args` for a fake Mac. `mac` is written to `folder` unless `home` is given."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if home is None:
        home = folder / "home"
        if mac is not None:
            mac.write(home)
        home.mkdir(exist_ok=True)
    output, log = folder / "output", folder / "guard.log"
    e = {
        "PATH": "%s:/usr/bin:/bin:/usr/sbin:/sbin" % BIN, "LANG": "en_US.UTF-8", "HOME": str(home), "TMPDIR": str(SANDBOX),
        "PYTHONPATH": str(GUARD), "PYTHONDONTWRITEBYTECODE": "1", "NLTK_DATA": str(NLTK_DATA),
        "FAKEMAC_REAL_HOME": REAL_HOME, "FAKEMAC_LOG": str(log),
        "WRAPPED_DB": str(home / "Library/Messages/chat.db"),
        "WRAPPED_ADDRESSBOOK": str(home / "Library/Application Support/AddressBook"),
        "WRAPPED_OUTPUT_DIR": str(output), "WRAPPED_CONTACT_OVERRIDES": str(home / "contacts_overrides.json"),
        "WRAPPED_TIMEZONE": mac.tz_name if mac else "America/Chicago",
        "WRAPPED_NOW": mac.now.isoformat() if mac else "2026-06-15T12:00:00-05:00",
        "WRAPPED_DUMP_INPUTS": str(output / "inputs.pkl"),
    }
    e.update(env or {})
    for name in drop_env:
        e.pop(name, None)
    if year is not None:
        args = ("--year", str(year)) + args
    p = subprocess.run([*prefix, python or sys.executable, str(ROOT / script), *args], cwd=str(folder), env=e,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return Result(p, output, log, mac, year)


# -- background runs ----------------------------------------------------------------------------------

RUNS = OrderedDict()


def named_run(function):
    """Register a function(folder) -> Result under its own name, for @pytest.mark.runs('name')."""
    RUNS[function.__name__] = function
    return function


class Runner:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=max(2, min(8, (os.cpu_count() or 2) - 1)))
        self.futures = {}

    def start(self, name):
        if name not in self.futures:
            self.futures[name] = self.pool.submit(RUNS[name], SANDBOX / "runs" / name)
        return self.futures[name]

    def __getitem__(self, name):
        return self.start(name).result()

    def test(self, item):
        """The body of a background test."""
        if item.nodeid not in self.futures:
            params = dict(item.callspec.params) if hasattr(item, "callspec") else {}
            if "tmp_path" in item.fixturenames:
                params["tmp_path"] = SANDBOX / "background" / ("%04d" % len(self.futures))
                params["tmp_path"].mkdir(parents=True)
            self.futures[item.nodeid] = self.pool.submit(item.obj, **params)
        return self.futures[item.nodeid]


RUNNER = Runner()


def pytest_configure(config):
    config.addinivalue_line("markers", "runs(*names): the background runs of main.py that a test reads")
    config.addinivalue_line("markers", "background: run the whole test in the background")


@pytest.hookimpl(tryfirst=True)
def pytest_runtestloop(session):
    if session.config.option.collectonly or "PYTEST_XDIST_WORKER" in os.environ:
        return                                          # with xdist, each worker starts what it needs
    for item in session.items:
        for mark in item.iter_markers("runs"):
            for name in mark.args:
                RUNNER.start(name)
    for item in session.items:
        if item.get_closest_marker("background"):
            RUNNER.test(item)


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if pyfuncitem.get_closest_marker("background"):
        RUNNER.test(pyfuncitem).result()
        return True


def pytest_unconfigure(config):
    RUNNER.pool.shutdown(wait=True, cancel_futures=True)


@pytest.fixture(scope="session")
def ran():
    """ran['name'] -> Result of a named run."""
    return RUNNER


@pytest.fixture(scope="session")
def demo():
    """The main fake Mac (see fakemac.demo)."""
    return _demo()


_lock = threading.RLock()
_cache = {}


def _demo():
    with _lock:
        if "demo" not in _cache:
            _cache["demo"] = fakemac.demo()
        return _cache["demo"]


def demo_home():
    """The demo Mac's home folder, written once. Runs only read it."""
    with _lock:
        if "home" not in _cache:
            _cache["home"] = _demo().write(SANDBOX / "demo-home")["home"]
        return _cache["home"]


@named_run
def demo_all(folder):
    return run_main(folder, home=demo_home(), mac=_demo())


@named_run
def demo_2026(folder):
    return run_main(folder, home=demo_home(), mac=_demo(), year=2026)


@named_run
def demo_2025(folder):
    return run_main(folder, home=demo_home(), mac=_demo(), year=2025)


def pytest_sessionfinish(session, exitstatus):
    """The guard's own log: nothing in the test process may have reached for the network or real data."""
    log = SANDBOX / "guard.log"
    if log.exists():
        bad = [x for x in log.read_text(encoding="utf-8").splitlines() if x.startswith(("PRIVATE", "NETWORK"))]
        if bad and session.exitstatus == 0:
            session.exitstatus = 1
            print("\nBlocked by tests/guard:\n" + "\n".join(bad))
