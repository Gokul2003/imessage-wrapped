"""The options of main.py, and the environment settings that let it run on any Mac."""
import json
import re
import sys

import pytest

from conftest import demo_home, named_run, run_main
from fakemac import ME, FakeMac


def small(name="Ana", n=8, **kw):
    m = FakeMac(**kw)
    p = m.saved(name, "Castellan", "+12025550101")
    c = m.direct(p)
    for year in (2025, 2026):
        for i in range(n):
            m.send(c, (ME, p)[i % 2], m.local(year, 4, 1 + i), "plain words here")
    return m


@pytest.mark.background
def test_help(tmp_path):
    run = run_main(tmp_path, "--help")
    assert run.code == 0
    for option in ("--year", "--all-time", "--db", "--open", "--iphone", "--no-photos", "--check"):
        assert option in run.out, option


@named_run
def cli_all_time(folder):
    return run_main(folder, "--all-time", mac=small())


@named_run
def cli_no_option(folder):
    return run_main(folder, mac=small())


@named_run
def cli_year(folder):
    return run_main(folder, mac=small(), year=2025)


@pytest.mark.runs("cli_all_time", "cli_no_option")
def test_all_time_is_the_default(ran):
    a, b = ran["cli_all_time"].ok(), ran["cli_no_option"].ok()
    assert a.report.name == b.report.name == "wrapped.html"
    assert a.stats == b.stats and a.stats["total_messages"] == 16
    assert a.stats["mode"] == "all"


@pytest.mark.runs("cli_year")
def test_one_year(ran):
    run = ran["cli_year"].ok()
    assert run.report.name == "wrapped_2025.html" and run.report.exists()
    assert run.stats["total_messages"] == 8 and run.stats["focus_year"] == 2025 and run.stats["mode"] == "year"


@pytest.mark.background
def test_year_and_all_time_together(tmp_path):
    """Either refused, or one of them wins; never both files and never a crash."""
    run = run_main(tmp_path, "--year", "2025", "--all-time", mac=small())
    assert "Traceback" not in run.said


@pytest.mark.background
def test_db_option_wins_over_the_environment(tmp_path):
    other = small("Zelda", n=6)
    db = other.write_chat_db(tmp_path / "other/copy of chat #1.db")
    run = run_main(tmp_path, "--db", str(db), mac=small()).ok()
    assert run.stats["total_messages"] == 12


@pytest.mark.background
def test_address_book_can_be_one_file(tmp_path):
    m = small()
    home = tmp_path / "home"
    book = m.write(home)["address_book"] / "AddressBook-v22.abcddb"
    run = run_main(tmp_path, home=home, mac=m, env={"WRAPPED_ADDRESSBOOK": str(book)}).ok()
    assert set(run.messages["contact_name"]) == {"Ana Castellan"}


@pytest.mark.background
def test_overrides_file(tmp_path):
    m = small()
    home = tmp_path / "home"
    m.write(home)
    (home / "contacts_overrides.json").write_text(json.dumps({"(202) 555-0101": "Annie"}), encoding="utf-8")
    run = run_main(tmp_path, home=home, mac=m).ok()
    assert set(run.messages["contact_name"]) == {"Annie"}


@pytest.mark.background
def test_overrides_can_rename_a_person_everywhere(tmp_path):
    """By the name on the card, so that a person with a number and an email stays one person."""
    m = FakeMac()
    p = m.saved("Ana", "Castellan", "+12025550101", more_handles=["ana@example.com"])
    c = m.direct(p)
    for i in range(12):
        m.send(c, (ME, p)[i % 2], m.local(2026, 4, 1 + i), "plain words here", via=p.handles[i // 6])
    home = m.write(tmp_path / "home")["home"]
    (home / "contacts_overrides.json").write_text(json.dumps({"Ana Castellan": "Annie"}), encoding="utf-8")
    run = run_main(tmp_path, home=home, mac=m).ok()
    assert set(run.messages["contact_name"]) == {"Annie"} and run.stats["direct"]["people"] == 1


@pytest.mark.background
def test_now_decides_what_is_still_in_the_future(tmp_path):
    m = small()
    run = run_main(tmp_path, mac=m, env={"WRAPPED_NOW": "2026-04-04T00:00:00Z"}).ok()
    assert run.stats["total_messages"] == 8 + 3                       # 1, 2 and 3 April 2026 at noon


# -- --check -------------------------------------------------------------------------------------------

@pytest.mark.background
def test_check_on_a_healthy_mac(tmp_path):
    run = run_main(tmp_path, "--check", mac=small())
    assert run.code == 0, run.said
    for word in ("python", "full disk access", "contacts|address book", "time ?zone", "America/Chicago", r"\b16\b"):
        assert re.search(word, run.out, re.I), "%s is not in:\n%s" % (word, run.out)
    assert not (run.output / "wrapped.html").exists()


@pytest.mark.background
def test_check_names_nobody(tmp_path):
    run = run_main(tmp_path, "--check", home=demo_home())
    assert run.code == 0, run.said
    for private in ("Castellan", "Okoro", "Lake House", "5550101", "2025550100", "example.com"):
        assert private not in run.said


@pytest.mark.parametrize("trouble", ["no database", "missing package", "not a mac"])
@pytest.mark.background
def test_check_reports_trouble(tmp_path, trouble):
    if trouble == "no database":
        run = run_main(tmp_path, "--check")
    elif trouble == "missing package":
        run = run_main(tmp_path, "--check", mac=small(), env={"FAKEMAC_MISSING": "nltk"})
        assert "nltk" in run.said
    else:
        run = run_main(tmp_path, "--check", env={"FAKEMAC_PLATFORM": "linux"}, drop_env=["WRAPPED_DB", "WRAPPED_ADDRESSBOOK"])
    assert run.code == 1, run.said
    assert "Traceback" not in run.said


@pytest.mark.background
def test_open_option_opens_the_story(tmp_path):
    run = run_main(tmp_path, "--open", mac=small()).ok()
    assert any("story.html" in x for x in run.logged("OPEN")), run.log
    assert 'href="wrapped.html"' in (run.output / "story.html").read_text(encoding="utf-8")


# Runs main.py, and shows what would go to the phone instead of waiting for one
WITHOUT_PHONE = [sys.executable, "-c", "import json, runpy, sys; sys.argv = sys.argv[2:]; sys.path.insert(0, sys.argv[0].rpartition('/')[0]); import iphone; "
                 "iphone.send = lambda story: print('SENT ' + json.dumps(story)); runpy.run_path(sys.argv[0], run_name='__main__')"]


@pytest.mark.background
def test_iphone_option_sends_the_data_of_the_story(tmp_path):
    """The pages are written as always, and then the phone's turn comes. What happens then is in test_iphone.py."""
    run = run_main(tmp_path, "--iphone", mac=small(), prefix=WITHOUT_PHONE).ok()
    story = json.loads(re.search("^SENT (.*)$", run.out, re.M)[1])
    assert story["total"] == 16 and story["number_one"]["name"] == "Ana Castellan"
    assert (run.output / "story.html").exists() and (run.output / "wrapped.html").exists()


@pytest.mark.background
def test_iphone_option_says_first_what_is_missing(tmp_path):
    """Then it waits for the person, who may want to sync the older messages before."""
    m = FakeMac()
    ana = m.saved("Ana", "Castellan", "+12025550101")
    chat = m.direct(ana)
    for i in range(12):
        m.send(chat, (ME, ana)[i % 2], m.local(2025, 11, 24 + i // 2), "plain words here")
    out = run_main(tmp_path, "--iphone", "--year", "2025", mac=m, prefix=WITHOUT_PHONE).ok().out
    assert 0 < out.find("no messages from before November 24, 2025") < out.find("SENT ")


@pytest.mark.background
def test_no_photos_option(tmp_path):
    run = run_main(tmp_path, "--no-photos", mac=small()).ok()
    for page in ("story.html", "wrapped.html"):
        assert "base64" not in (run.output / page).read_text(encoding="utf-8")


@pytest.mark.background
def test_without_open_nothing_is_opened(tmp_path):
    assert not run_main(tmp_path, mac=small()).ok().logged("OPEN")
