"""The whole program on a Mac that has only a home folder: no settings, real file locations."""
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

from conftest import GUARD, ROOT, demo_home, named_run, run_main

SETTINGS = ["WRAPPED_DB", "WRAPPED_ADDRESSBOOK", "WRAPPED_CONTACT_OVERRIDES"]


def on_a_plain_mac(folder, **kw):
    """Only HOME says where things are, the way it is for somebody who just cloned the repository.
    The output folder, the clock and the time zone are still set, so that the answers are known."""
    return run_main(folder, home=demo_home(), drop_env=SETTINGS, **kw)


@named_run
def plain_all(folder):
    return on_a_plain_mac(folder)


@named_run
def plain_2026(folder):
    return on_a_plain_mac(folder, year=2026)


@pytest.mark.runs("plain_all", "plain_2026", "demo_all", "demo_2026")
@pytest.mark.parametrize("mode", ["all", "2026"])
def test_default_locations_give_the_same_report(ran, mode):
    plain, demo = ran["plain_" + mode].ok(), ran["demo_" + mode].ok()
    assert plain.stats == demo.stats
    assert plain.html == demo.html, "the same messages must give the same page, every time"


@pytest.mark.runs("plain_all", "plain_2026")
def test_the_right_files_are_written(ran):
    out = ran["plain_all"].ok().output
    assert (out / "data/messages.parquet").stat().st_size > 10000
    assert (out / "data/stats.json").exists()
    assert (ran["plain_2026"].ok().output / "data/stats_2026.json").exists()


@pytest.mark.parametrize("how", [pytest.param(h, marks=pytest.mark.runs("contacts_" + h)) for h in ("denied", "empty", "broken")])
def test_names_come_from_the_address_book_when_contacts_says_no(ran, how):
    """The Contacts framework is installed but access was refused, returns nothing, or fails."""
    run = ran["contacts_" + how].ok()
    assert run.logged("CONTACTS"), "the framework was not even tried"
    assert "Ana Castellan" in set(run.inputs["top_contacts"]["contact_name"])


for _how in ("denied", "empty", "broken"):
    def _run(folder, how=_how):
        return on_a_plain_mac(folder, year=2026, env={"FAKEMAC_CONTACTS": how})
    _run.__name__ = "contacts_" + _how
    named_run(_run)


# -- the page ------------------------------------------------------------------------------------------------

class Page(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.stack, self.trouble, self.words, self.tags, self.ids = [], [], [], set(), []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.ids += [v for k, v in attrs if k == "id"]
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.add(tag)
        self.ids += [v for k, v in attrs if k == "id"]

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            if tag not in ("p", "li"):
                self.trouble.append("</%s> closes <%s>" % (tag, self.stack[-1]))
            while self.stack.pop() != tag:
                pass
        else:
            self.trouble.append("stray </%s>" % tag)

    def handle_data(self, data):
        if not self.stack or self.stack[-1] not in ("script", "style"):
            self.words.append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self.words))


PAGES = [pytest.param(n, marks=pytest.mark.runs(n)) for n in ("demo_all", "demo_2026", "demo_2025")]


@pytest.fixture(params=PAGES)
def run(request, ran):
    return ran[request.param].ok()


def test_the_page_is_well_formed(run):
    page = Page(run.html)
    assert not page.trouble, page.trouble[:5]
    assert not page.stack, page.stack
    doubled = {i for i in page.ids if page.ids.count(i) > 1}
    assert not doubled


def test_the_page_shows_the_totals(run):
    text = Page(run.html).text
    want = run.expected
    for n in (want["total"], want["sent"], want["received"]):
        assert "{:,}".format(n) in text, n
    top = max(want["people"], key=lambda p: p["total"])
    assert top["label"] in text and "{:,}".format(top["total"]) in text


def test_the_page_has_no_broken_values(run):
    text = Page(run.html).text
    for junk in (" nan ", "NaN", "None", "NaT", "Infinity", "undefined", "[object", "{}", "Timestamp("):
        assert junk not in text, junk


def test_names_cannot_inject_html(run):
    """One contact is called <b>Bobby</b> & "Tables"."""
    assert "<b>Bobby</b>" not in re.sub(r"<script.*?</script>", "", run.html, flags=re.S)
    if run.year != 2025:
        assert '<b>Bobby</b> & "Tables"' in Page(run.html).text or "Bobby" in Page(run.html).text


@pytest.mark.skipif(not shutil.which("bash") or not (ROOT / "wrapped").exists(), reason="no launcher")
def test_the_launcher_script(tmp_path):
    """Only what can be checked without installing anything."""
    script = str(ROOT / "wrapped")
    assert os.access(script, os.X_OK), "it must be executable after git clone"
    assert subprocess.run(["/bin/bash", "-n", script]).returncode == 0
    p = subprocess.run([script, "--help"], cwd=str(tmp_path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                       env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONPATH": str(GUARD)}, timeout=20)
    assert p.returncode == 0 and "--year" in p.stdout
