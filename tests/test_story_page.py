"""The click-through story that main.py writes: right totals for one-on-one and groups, never empty."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def mac(tmp_path_factory):
    folder = tmp_path_factory.mktemp("storymac")
    subprocess.run([sys.executable, str(ROOT / "tests" / "fakemac.py"), str(folder), "--timezone", "America/Chicago"],
                   check=True, capture_output=True)
    env = {**os.environ, "HOME": str(folder), "WRAPPED_OUTPUT_DIR": str(folder / "output"),
           "WRAPPED_DB": str(folder / "Library/Messages/chat.db"),
           "WRAPPED_ADDRESSBOOK": str(folder / "Library/Application Support/AddressBook"),
           "WRAPPED_TIMEZONE": "America/Chicago", "WRAPPED_NOW": "2026-06-15T12:00:00-05:00"}
    for options in (["--year", "2026"], []):
        done = subprocess.run([sys.executable, str(ROOT / "main.py"), *options], env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        assert "could not be made" not in done.stderr, done.stderr
    return folder


@pytest.mark.parametrize("period, suffix", [("2026", "_2026"), ("all", "")])
def test_story_shows_the_right_totals(mac, period, suffix):
    page = (mac / "output" / f"story{suffix}.html").read_text(encoding="utf-8")
    right = json.loads((mac / "expected.json").read_text(encoding="utf-8"))[period]
    shown = re.search(r'<section class="card[^>]*id="c-total".*?</section>', page, re.S).group(0)
    for count in (right["total"], right["direct"]["total"], right["group"]["total"]):
        assert f"{count:,}" in shown
    assert f"{right['direct']['sent']:,}" in page and f"{right['direct']['received']:,}" in page


@pytest.mark.parametrize("suffix", ["_2026", ""])
def test_story_is_complete_and_links_to_the_report(mac, suffix):
    page = (mac / "output" / f"story{suffix}.html").read_text(encoding="utf-8")
    cards = re.findall(r'id="c-(\w+)"', page)
    for card in ("intro", "total", "split", "numberone", "topfive", "groups", "busiest", "clock", "summary"):
        assert card in cards
    assert f'href="wrapped{suffix}.html"' in page
    assert not re.search(r'(?:src|href)="https?:', page)


def test_a_photo_never_outgrows_its_frame():
    """Without a definite row, `height:100%` means the picture's own height: tall photos were drawn too big and cut off."""
    from story.words import AVATAR_CSS
    frame = re.search(r"\.av\{(.*?)\}", AVATAR_CSS, re.S).group(1)
    picture = re.search(r"\.av img\{(.*?)\}", AVATAR_CSS, re.S).group(1)
    assert "grid-template:100%/100%" in frame and "overflow:hidden" in frame
    assert "width:100%;height:100%;object-fit:cover;object-position:50% 34%" in picture      # faces sit above the middle
