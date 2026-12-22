"""Open Apple's SQLite databases read-only, with clear messages when macOS says no."""
import errno
import sqlite3
from pathlib import Path

import config
from config import WrappedError

FULL_DISK_ACCESS_HELP = (
    "macOS is not letting this app read your Messages. Turn on System Settings > Privacy & Security > "
    "Full Disk Access for the app you run this from (Terminal, iTerm, VS Code...), quit that app "
    "completely, open it again and retry.")

EMPTY_DATABASE_HELP = (
    "The Messages database is empty. Open the Messages app, let it load your conversations, then try again.")


def open_readonly(path, table):
    """Read-only connection to an SQLite file that must have `table`. Raises sqlite3.Error."""
    failure = None
    # A copy without its -wal and -shm files cannot be opened with mode=ro alone; immutable=1 can.
    # With a -wal file it would silently miss the newest rows, so it is not tried then.
    immutable = [] if Path(f"{path}-wal").exists() else ['mode=ro&immutable=1']
    for options in ['mode=ro'] + immutable:
        conn = None
        try:
            conn = sqlite3.connect(f"{Path(path).resolve().as_uri()}?{options}", uri=True)
            conn.text_factory = lambda b: b.decode('utf-8', 'replace')
            conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
            return conn
        except sqlite3.Error as e:
            failure = failure or e
            if conn is not None:
                conn.close()
    raise failure


def table_columns(conn, table):
    """Column names of a table (older macOS versions have fewer)."""
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def connect_db():
    """Connect to the Messages database. Raises WrappedError when it cannot be read."""
    path = Path(config.CHAT_DB_PATH)
    try:
        with open(path, 'rb') as f:
            f.read(1)
    except FileNotFoundError:
        raise WrappedError(f"There is no Messages history at {path}. Open the Messages app on this Mac, sign in "
                           "and let it load your conversations, or point --db at a copy of chat.db.")
    except OSError as e:
        if e.errno in (errno.EPERM, errno.EACCES):
            raise WrappedError(FULL_DISK_ACCESS_HELP)
        raise WrappedError(f"The Messages history at {path} cannot be read: {e.strerror}.")
    try:
        return open_readonly(path, 'message')
    except sqlite3.Error as e:
        text = str(e)
        if 'authorization denied' in text or 'unable to open' in text:
            raise WrappedError(FULL_DISK_ACCESS_HELP)
        if 'locked' in text:
            raise WrappedError("The Messages database is busy. Quit the Messages app and try again.")
        if path.stat().st_size == 0 or (path == config.DEFAULT_CHAT_DB_PATH and 'no such table' in text):
            raise WrappedError(EMPTY_DATABASE_HELP)
        raise WrappedError(f"{path} is not a Messages database ({text}). Point --db at a copy of chat.db.")
