"""The long report (report.py): what each number counts, faces, and what the page may contain."""
import copy
import html
import re

import pandas as pd
import pytest

from report import generate_report, mask_name, names_shown

DEMO = [pytest.param(n, marks=pytest.mark.runs(n)) for n in ("demo_all", "demo_2026")]
PIXEL = "data:image/png;base64,iVBORw0KGgo="


@pytest.fixture(params=DEMO)
def run(request, ran):
    return ran[request.param].ok()


def section(page, key):
    """The words of one section, as somebody would read them."""
    part = re.search(r'<(section|header|footer)[^>]*%s.*?</\1>' % key, page, re.S).group()
    part = re.sub(r"</?(span class=.nw.|span|bdi)>", "", part)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def test_totals_include_groups_and_people_do_not(run):
    page, want = generate_report(**run.inputs), run.expected
    direct, group = want["direct"], want["group"]
    top = int(run.inputs["top_contacts"].iloc[0]["total_messages"])
    hero = section(page, "hero")
    assert f"{want['total']:,} message" in hero
    assert f"{direct['total']:,} one-on-one, with {direct['people']:,} people" in hero
    assert f"{group['total']:,} in {group['chats']:,} group chats" in hero
    assert f"They sent {want['received']:,}" in section(page, 'id="numbers"')
    people = section(page, 'id="people"')
    assert people.startswith("One-on-one") and f"{top:,} messages" in people
    assert f"{top / direct['total'] * 100:.0f}% of your one-on-one" in people


def test_every_group_chat_stands_on_its_own(run):
    page, groups = generate_report(**run.inputs), run.inputs["top_groups"].head(9)
    text = section(page, 'id="groups"')
    for g in groups.itertuples():
        assert f"{g.total:,}" in text and str(g.group_name if hasattr(g, "group_name") else g.name) in text
    assert "wrote the most across your groups" in text


def test_time_zone_and_what_was_left_out(run):
    kwargs = copy.deepcopy(run.inputs)
    kwargs["stats"]["timezone"] = "Europe/Lisbon"
    page = generate_report(**kwargs)
    assert "Europe/Lisbon" in section(page, 'id="rhythm"') and "America/Chicago" not in page
    foot, left_out = section(page, "r ink"), kwargs["stats"]["excluded_by_kind"]
    for kind, column in (("direct", 0), ("group", 1)):
        n = left_out[kind].get("reactions", 0)
        assert re.search(r"Tapbacks and other reactions ([\d,]+) ([\d,]+)", foot).groups()[column] == f"{n:,}"


def test_photos_or_initials(run):
    names = names_shown(**run.inputs)
    assert names[0] == mask_name(run.inputs["top_contacts"].iloc[0]["contact_name"])
    plain = generate_report(**run.inputs)
    assert "<img" not in plain
    groups = run.inputs["top_groups"].assign(photo=None)
    groups.loc[groups.index[0], "photo"] = PIXEL
    page = generate_report(**{**run.inputs, "top_groups": groups, "photos": {names[0]: PIXEL}, "initials": {names[1]: "QZ"}})
    assert PIXEL in page.split('id="people"')[1].split("</section>")[0]
    assert PIXEL in page.split('id="groups"')[1].split("</section>")[0]
    assert ">QZ<" in page and ">QZ<" not in plain


def test_emoji_counts_texts_when_known(run):
    kwargs = copy.deepcopy(run.inputs)
    kwargs["stats"]["top_emoji"]["texts"] = 41
    assert "You sent it in 41 texts." in section(generate_report(**kwargs), 'id="emoji"')
    del kwargs["stats"]["top_emoji"]["texts"]
    assert "You sent it %s time" % format(kwargs["stats"]["top_emoji"]["count"], ",") in section(generate_report(**kwargs), 'id="emoji"')


def test_the_page_stands_alone(run):
    page = generate_report(**run.inputs)
    assert "<script" not in page and not re.search(r"""(src|href)=["']?(https?:)?//""", page)
    assert "default-src 'none'" in page and len(page) < 300_000


@pytest.mark.parametrize("name,shown", [("Ana <b>", "Ana <b>"), ("ana@example.com", "Unsaved contact"),
                                        (None, None), (float("nan"), None), (pd.NA, None), (" ", None)])
def test_mask_name(name, shown):
    assert mask_name(name) == shown
