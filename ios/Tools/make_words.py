#!/usr/bin/env python3
"""Writes ios/Wrapped/Resources/Words.deflate: the word lists of story/data.py, for finding your sayings on the phone.

    venv/bin/python ios/Tools/make_words.py

A line for each list, with its name first. The dictionary is /usr/share/dict/words of this Mac (Webster's of 1934, no longer under
copyright), because an iPhone has none. tests/test_ios_app.py fails when the file does not fit story/data.py any more.
"""
import os
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "ios/Wrapped/Resources/Words.deflate"


def lists():
    """{name: words}"""
    from story import data
    plain, proper = data._english()
    # A word with a letter that is no ASCII would be in the wrong place for a search by bytes
    assert plain and all(w.isascii() for w in plain | proper), "no word list on this Mac"
    return {"shorthand": data._SHORTHAND, "plain": data._PLAIN, "bad_start": data._BAD_START, "bad_end": data._BAD_END, "private": data._PRIVATE,
            "keep_apostrophe": data._KEEP_APOSTROPHE, "dictionary": plain, "proper": proper}


def pack(words):
    text = "".join("\n" + " ".join([name, *sorted(some)]) for name, some in words.items())
    squeeze = zlib.compressobj(9, zlib.DEFLATED, -15)       # Without a header: that is what Foundation calls zlib
    return squeeze.compress(text.encode()) + squeeze.flush()


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as folder:           # Importing the program must not touch the real messages
        os.environ.update(WRAPPED_DB=folder + "/none", WRAPPED_OUTPUT_DIR=folder + "/output", WRAPPED_ADDRESSBOOK=folder + "/none")
        packed = pack(lists())
    FILE.write_bytes(packed)
    print(f"{FILE.relative_to(ROOT)}: {len(packed) / 1e6:.2f} MB")
