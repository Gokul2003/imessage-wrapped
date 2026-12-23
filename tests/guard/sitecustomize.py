"""Loaded by every Python the tests start (it is first on PYTHONPATH), and by conftest itself.

It is the safety net of the test suite, and it plays the parts of a Mac that a test cannot have:

- Nothing may read the real Messages history or the real address book (FAKEMAC_REAL_HOME).
- Nothing may use the network. An attempt is written to FAKEMAC_LOG and refused. Only a connection
  from this machine to itself is allowed: that is how the tests play the iPhone.
- The Contacts framework is not importable, unless FAKEMAC_CONTACTS says how it should behave.
- Nothing may open a window: conftest puts a stand-in for `open` first on PATH, which only writes to
  the log, and the real one is refused.
- FAKEMAC_PLATFORM=linux pretends to be another system, FAKEMAC_NO_ACCESS=1 pretends that Full Disk
  Access is off, FAKEMAC_MISSING=a,b pretends that packages are not installed.
"""
import os
import sys

_LOG = os.environ.get("FAKEMAC_LOG")
_REAL = os.environ.get("FAKEMAC_REAL_HOME") or ""
_PRIVATE = tuple(os.path.join(_REAL, p) for p in ("Library/Messages", "Library/Application Support/AddressBook")) if _REAL else ()
_NO_ACCESS = os.environ.get("FAKEMAC_NO_ACCESS")
_MISSING = {m for m in os.environ.get("FAKEMAC_MISSING", "").split(",") if m}


def note(kind, detail):
    if _LOG:
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write("%s\t%s\n" % (kind, detail))


def _text(value):
    try:
        return os.fsdecode(value)
    except TypeError:
        return str(value)


def _is_private(path):
    path = _text(path)
    if path.startswith("file:"):
        from urllib.parse import unquote
        path = unquote(path[5:].split("?")[0])
        path = "/" + path.lstrip("/")
    return any(path == p or path.startswith(p + "/") for p in _PRIVATE)


def _which(name):
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if os.access(os.path.join(folder, name), os.X_OK):
            return os.path.join(folder, name)


def _hook(event, args):
    if event in ("open", "sqlite3.connect", "os.listdir", "os.scandir") and args and _PRIVATE:
        if not isinstance(args[0], int) and args[0] is not None and _is_private(args[0]):
            note("PRIVATE", "%s %s" % (event, _text(args[0])))
            raise RuntimeError("a test tried to read the real Messages or Contacts data: %s" % event)
    if event == "sqlite3.connect" and _NO_ACCESS and "chat.db" in _text(args[0]):
        import sqlite3
        raise sqlite3.DatabaseError("authorization denied")
    if event == "open" and _NO_ACCESS and args and "chat.db" in _text(args[0]):
        raise PermissionError(1, "Operation not permitted", _text(args[0]))
    if event in ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"):
        target = args[1] if event in ("socket.connect", "socket.sendto") else args[0]
        if event == "socket.connect" and isinstance(target, (str, bytes)):
            return                                      # a local (unix) socket
        if event in ("socket.connect", "socket.getaddrinfo") and (target if isinstance(target, str) else target[0]) == "127.0.0.1":
            return
        note("NETWORK", "%s %s" % (event, target))
        raise OSError("the network is off in the tests")
    if event == "subprocess.Popen":
        argv = args[1] if isinstance(args[1], (list, tuple)) else [args[1]]
        words = [_text(a) for a in argv]
        name = os.path.basename(_text(args[0]) if args[0] else words[0])
        if name == "osascript" or "/usr/bin/open" in words or (name == "open" and _which("open") == "/usr/bin/open"):
            note("OPEN", " ".join(words))
            raise OSError("windows are off in the tests")
        if name in ("curl", "wget", "pip", "pip3") or "pip" in words[1:3]:
            note("NETWORK", " ".join(words))
            raise OSError("the network is off in the tests")


sys.addaudithook(_hook)


class _Gate:
    """Stands in front of one of Python's import finders and hides what is 'not installed'."""

    def __init__(self, finder):
        self._finder = finder

    def __getattr__(self, name):
        return getattr(self._finder, name)

    def find_spec(self, name, path=None, target=None):
        top = name.split(".")[0]
        if top in _MISSING:
            return None
        if top == "Contacts":
            note("CONTACTS", name)
            if not os.environ.get("FAKEMAC_CONTACTS"):
                return None
            from importlib.util import spec_from_file_location
            return spec_from_file_location("Contacts", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_contacts.py"))
        return self._finder.find_spec(name, path, target)


sys.meta_path[:] = [_Gate(f) for f in sys.meta_path]

if os.environ.get("FAKEMAC_PLATFORM"):
    import platform
    import subprocess  # noqa: F401  (these look at the platform while they are being imported)
    import sysconfig
    import zoneinfo  # noqa: F401
    sysconfig.get_config_vars()
    sys.platform = os.environ["FAKEMAC_PLATFORM"]
    platform.system = lambda: sys.platform.capitalize()
