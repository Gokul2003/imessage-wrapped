"""The Mac app in mac/ is made from this repository's code, and the website hands it out."""
import json
import re
import shutil
import subprocess

import pytest

from conftest import ROOT
from test_privacy import plain_connects

MAC, SITE = ROOT / "mac", ROOT / "web/landing"


@pytest.mark.skipif(not shutil.which("patch"), reason="needs patch")
def test_the_changes_for_the_app_still_fit_the_code(tmp_path):
    """mac/build.sh puts engine/app.patch on a copy of the code. After a change to the code it may no longer fit."""
    for folder in (".", "analysis", "story"):
        (tmp_path / folder).mkdir(exist_ok=True)
        for f in (ROOT / folder).glob("*.py"):
            shutil.copy(str(f), str(tmp_path / folder))
    p = subprocess.run(["patch", "-N", "-F0", "-p1", "-d", str(tmp_path), "-i", str(MAC / "engine/app.patch")],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8")
    assert p.returncode == 0, p.stdout
    for f in tmp_path.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        compile(text, str(f), "exec")
        assert not plain_connects(text), "%s could write to a database" % f.name
    assert (tmp_path / "webstory.py").exists()


def test_the_website_hands_out_the_file_the_build_makes():
    site = (SITE / "site.js").read_text(encoding="utf-8")
    name = re.search(r"APP = '([^']+)'", site).group(1)
    for script in ("build.sh", "release.sh"):
        assert 'DISK="$OUT/%s"' % name in (MAC / script).read_text(encoding="utf-8")
    sent_on = {r["source"]: r["destination"] for r in json.loads((SITE / "vercel.json").read_text(encoding="utf-8"))["redirects"]}
    newest = "https://github.com/Gokul2003/imessage-wrapped/releases/latest/download/" + name
    assert sent_on["/" + name] == newest
    assert sent_on["/Year-in-Yap.zip"] == newest, "the address of the first versions gives the same file"
    page = (SITE / "index.html").read_text(encoding="utf-8")
    assert set(re.findall(r'href="([^"]+)" download', page)) == {name}


def test_the_first_names_of_the_website_lead_to_the_present_one():
    """All of it. "/:path*" would leave out the front page itself, and that one shows nothing without its style sheet."""
    rules = [r for r in json.loads((SITE / "vercel.json").read_text(encoding="utf-8"))["redirects"] if "has" in r]
    assert len(rules) == 2
    assert {(r["source"], r["destination"]) for r in rules} == {("/(.*)", "https://yearinyap.vercel.app/$1")}


def test_the_website_names_the_app_and_its_button_as_they_are():
    plist = (MAC / "Support/Info.plist").read_text(encoding="utf-8")
    name = re.search(r"<key>CFBundleName</key><string>([^<]+)", plist).group(1)
    oldest = re.search(r"<key>LSMinimumSystemVersion</key><string>(\d+)", plist).group(1)
    button = re.search(r'id="go">([^<]+)</button>', (MAC / "web/index.html").read_text(encoding="utf-8")).group(1)
    page = (SITE / "index.html").read_text(encoding="utf-8")
    steps = re.search(r'data-pane="get".*?</ol>', page, re.S).group()
    assert "<strong>%s</strong>" % name in steps and "Click <strong>%s</strong>" % button in steps
    assert "It needs macOS %s or newer." % oldest in page


def test_the_self_test_is_not_in_the_app_people_get():
    """It can write somebody's story to a folder without asking."""
    build = (MAC / "build.sh").read_text(encoding="utf-8").split("\n")
    assert '  "") OUT=build TEST= ;;' in build
    assert not [f.name for f in (MAC / "Sources").iterdir() if "class SelfTest" in f.read_text(encoding="utf-8")]
