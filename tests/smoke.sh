#!/bin/bash
# The whole way for real: writes an invented Mac into folder $1, runs ./wrapped on it like a new user
# would (first setup included), and compares the main numbers with the right answers.
# Needs the internet when the environment is not set up yet.
set -eu

[ $# -eq 1 ] || { echo "usage: tests/smoke.sh FOLDER" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd -P)
mkdir -p "$1"
mac=$(cd "$1" && pwd -P)

"${WRAPPED_PYTHON:-python3}" "$repo/tests/fakemac.py" "$mac" --timezone America/Chicago

export HOME=$mac WRAPPED_OUTPUT_DIR=$mac/output
export WRAPPED_TIMEZONE=America/Chicago WRAPPED_NOW=2026-06-15T12:00:00-05:00
export WRAPPED_ADDRESSBOOK="$mac/Library/Application Support/AddressBook"
unset WRAPPED_DB
cd / # it must not depend on the current folder

"$repo/wrapped" --check
"$repo/wrapped" --no-open
"$repo/wrapped" --year 2025 --no-open
"$repo/wrapped" --all-time --no-open

"$repo/venv/bin/python" - "$mac" <<'PY'
import json
import sys
from pathlib import Path

mac = Path(sys.argv[1])
answers = json.loads((mac / "expected.json").read_text(encoding="utf-8"))
wrong = 0
for period, suffix in (("2026", "_2026"), ("2025", "_2025"), ("all", "")):
    page = mac / "output" / f"wrapped{suffix}.html"
    html = page.read_text(encoding="utf-8")
    assert "</html>" in html, f"{page} is incomplete"
    story = (mac / "output" / f"story{suffix}.html").read_text(encoding="utf-8")
    assert "</html>" in story, f"the story for {period} is incomplete"
    for count in (answers[period]["total"], answers[period]["direct"]["total"], answers[period]["group"]["total"]):
        assert f"{count:,}" in story, f"the story for {period} does not show {count:,}"
    stats = json.loads((mac / "output" / "data" / f"stats{suffix}.json").read_text(encoding="utf-8"))
    right = answers[period]
    pairs = [("total", stats["total_messages"], right["total"])]
    for kind, keys in (("direct", ("total", "sent", "received", "people")), ("group", ("total", "sent", "received", "chats"))):
        pairs += [(f"{kind} {key}", stats[kind][key], right[kind][key]) for key in keys]
    for name, got, want in pairs:
        mark = "ok" if got == want else "WRONG"
        wrong += got != want
        print(f"{period:>5} {name:<16} {got:>6} {mark}" + ("" if got == want else f" (should be {want})"))
sys.exit(1 if wrong else 0)
PY
echo "Smoke test passed."
