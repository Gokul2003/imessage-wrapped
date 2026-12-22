"""What groups and people outside Contacts are called, and which chat rows are one conversation."""
from collections import Counter

import pytest

from checks import PRIVATE, base
from conftest import named_run, run_main
from fakemac import ME, FakeMac, Person


@named_run
def labels(folder):
    m = FakeMac()
    p = {n: m.saved(n, last, "+1202555%04d" % (120 + i)) for i, (n, last) in enumerate(
        [("Ana", "Castellan"), ("Ben", "Okoro"), ("Cy", "Lindqvist"), ("Dee", "Varga"), ("Eli", "Marchetti")])}
    m.cards[1]["emails"], m.cards[3]["phones"] = ["ana@example.com"], m.cards[3]["phones"] + ["(202) 555-0118"]
    u = [m.stranger("+1312555%04d" % n) for n in range(120, 130)]
    clock = [0]

    def fill(g, tag, **voices):
        """Give each named member (or u0..u9, me) the stated number of messages."""
        for who, n in voices.items():
            sender = ME if who == "me" else u[int(who[1])] if who[0] == "u" else p[who]
            for _ in range(n):
                clock[0] += 1
                m.send(g, sender, m.local(2026, 1 + clock[0] // 1200, 1 + clock[0] // 60 % 20, 10, clock[0] % 60), "group talk", tag=tag)

    fill(m.group(None, [p["Ana"], p["Ben"], p["Cy"]]), "three saved", Ana=2, Ben=5, Cy=3, me=1)
    fill(m.group(None, list(p.values()) + u[:2]), "five saved, two not", Ana=1, Ben=2, Cy=6, Dee=4, Eli=5, u0=9, me=2)
    fill(m.group(None, [p["Ana"], u[0]]), "one saved, one not", Ana=1, u0=4, me=1)
    fill(m.group("   ", [p["Dee"], u[1]]), "blank name", Dee=2, me=3)
    fill(m.group(None, u[2:5]), "nobody saved", u2=2, u3=3, me=1)
    fill(m.group("Trip 🏔 <i>2026</i> & more", [p["Eli"]] + u[:2]), "odd name", Eli=3, me=4)
    fill(m.group("+1 (312) 555-0120 & +1 (312) 555-0121", [u[0], u[1]]), "numbers as a name", u0=8, me=5)

    # One unnamed group stored twice (iMessage and SMS): the same people and no name
    twice = m.group(None, [p["Ben"], p["Dee"]])
    m.group_chat(twice, service="SMS")
    fill(twice, "stored twice", Ben=6, Dee=4)
    for i in range(3):
        m.send(twice, ME, m.local(2026, 5, 1 + i), "over text message", via=1, service="SMS", tag="stored twice")
    # One group with a name on only one of its two chat rows; the group_id ties them together
    once = m.group("Garden Club", [p["Ana"], p["Dee"]], group_id="GARDEN")
    m.group_chat(once, service="SMS", group_id="GARDEN", name=None, members=[p["Ana"]])
    fill(once, "named once", Ana=3, Dee=2, me=6)
    m.send(once, ME, m.local(2026, 5, 20), "over text message", via=1, service="SMS", tag="named once")
    # The SMS copy lists one person by email and another by a second number
    moved = m.group("Moved House", [p["Ana"], p["Cy"]])
    m.group_chat(moved, service="SMS", members=[Person("", ["ana@example.com"]), Person("", ["+12025550118"])])
    fill(moved, "listed by email", Ana=4, Cy=2, me=1)
    m.send(moved, ME, m.local(2026, 5, 21), "over text message", via=1, service="SMS", tag="listed by email")
    # A group whose participant list includes the owner's own number
    mine = m.group(None, [p["Cy"], p["Eli"]])
    m._chj.append((mine.chats[0], m._handle(m.me_phone, "iMessage")))
    fill(mine, "own number listed", Cy=7, Eli=6, me=2)

    # Unsaved people whose labels would be the same
    for i, handle in enumerate(("+12125550142", "+13125550142", "+447700900142", "pal@example.net", "chum@example.org")):
        q = m.stranger(handle)
        c = m.direct(q)
        for k in range(6 + 2 * i):
            m.send(c, (ME, q)[k % 2], m.local(2026, 4, 1 + k, 9, i), "do I know you", tag=handle)
    # Saved people with names that look a little like an address or a number
    for i, (first, last) in enumerate(ODD_NAMES):
        q = m.saved(first, last, "+1415555%04d" % (120 + i))
        c = m.direct(q)
        for k in range(20 + i):
            m.send(c, (ME, q)[k % 2], m.local(2026, 3, 1 + k, 9, i), "saved under this name", tag=q.label)
    m.check()
    return run_main(folder, mac=m)


ODD_NAMES = [("Sam", "@ the gym"), ("Mia 🌸", None), ("Unit 4", "12-14"), ("  Pat ", " Lee "), ("O'Brien-Smith,", "Dr. J."), ("Unknown", "Bob"),
             ("Al 2024", None), ("4040", None), ("K9", "99"), ("+1 Guest", None)]


@pytest.mark.runs("labels")
@pytest.mark.parametrize("name", ODD_NAMES, ids=lambda n: ascii(n[0]))
def test_saved_names_are_shown_as_saved(run, name):
    want = " ".join(x for x in name if x).split()
    names = Counter(" ".join(n.split()) for n in run.messages.loc[~run.messages["is_group"], "contact_name"])
    assert names[" ".join(want)] == 20 + ODD_NAMES.index(name)


@pytest.fixture(scope="module")
def run(ran):
    return ran["labels"].ok()


@pytest.fixture(scope="module")
def label_of(run):
    tags = {r.id: r.tag for r in run.mac.rows}
    out = {}
    for row in run.messages.to_dict("records"):
        out.setdefault(tags[int(row["message_id"])], set()).add((row["group_name"], row["contact_name"] if not row["is_group"] else None))
    return {tag: next(iter(v)) if len(v) == 1 else v for tag, v in out.items()}


GROUPS = {
    "three saved": "Ben, Cy, Ana",
    "five saved, two not": "Cy, Eli, Dee + 4 more",
    "one saved, one not": "Ana + 1 more",
    "blank name": "Dee + 1 more",
    "odd name": "Trip 🏔 <i>2026</i> & more",
    "stored twice": "Ben, Dee",
    "named once": "Garden Club",
    "own number listed": "Cy, Eli",
    "listed by email": "Moved House",
}


@pytest.mark.runs("labels")
@pytest.mark.parametrize("tag", GROUPS)
def test_group_label(label_of, tag):
    assert label_of[tag] == (GROUPS[tag], None)


@pytest.mark.runs("labels")
@pytest.mark.parametrize("tag", ["nobody saved", "numbers as a name"])
def test_no_numbers_in_group_labels(label_of, tag):
    name, _ = label_of[tag]
    assert name.strip() and not PRIVATE.search(name), name


@pytest.mark.runs("labels")
def test_named_flag_and_member_count(run):
    top = {g["name"]: (g["named"], g["members"]) for g in run.stats["group"]["top"]}
    assert top["Trip 🏔 <i>2026</i> & more"] == (True, 3)
    assert top["Ben, Cy, Ana"] == (False, 3)
    assert top["Cy, Eli, Dee + 4 more"] == (False, 7)
    assert top["Cy, Eli"] == (False, 2), "you are not one of the others"
    assert top["Ben, Dee"] == (False, 2)
    assert top["Garden Club"] == (True, 2)
    assert run.stats["group"]["chats"] == 11


@pytest.mark.runs("labels")
def test_unsaved_people_stay_apart(run, label_of):
    handles = ["+12125550142", "+13125550142", "+447700900142", "pal@example.net", "chum@example.org"]
    names = [label_of[h][1] for h in handles]
    assert len(set(names)) == 5, names
    assert [base(n) for n in names] == ["Unsaved ·0142"] * 3 + ["Unsaved email"] * 2
    direct = run.messages[~run.messages["is_group"]]
    counts = Counter(direct["contact_name"])
    assert [counts[n] for n in names] == [6 + 2 * i for i in range(5)]


@pytest.mark.runs("labels")
def test_odd_group_name_is_escaped_in_the_page(run):
    assert "<i>2026</i>" not in run.html


# -- two cards with one name -------------------------------------------------------------------------------

@named_run
def same_name(folder):
    m = FakeMac()
    first, second = m.saved("Sam", "Carter", "+12025550131"), m.saved("Sam", "Carter", "+13125550131", source=1)
    other = m.saved("Ana", "Castellan", "+12025550101", more_handles=["ana@example.com"])
    for i, (p, via, n) in enumerate(((first, None, 20), (second, None, 14), (other, None, 8), (other, "ana@example.com", 6))):
        c = next((c for c in m.convos if c.person is p), None) or m.direct(p)
        for k in range(n):
            m.send(c, (ME, p)[k % 2], m.local(2026, 3, 1 + k, 9, i), "hello again", via=via, tag="%s %s" % (p.handles[0], via))
    return run_main(folder, mac=m)


@pytest.mark.runs("same_name")
def test_two_cards_with_one_name_lose_nothing(ran):
    """Usually one person with two cards, sometimes two people. Either way every message is counted
    once, and if they are shown as one the program says so."""
    run = ran["same_name"].ok()
    direct = Counter(run.messages["contact_name"])
    sams = {n: c for n, c in direct.items() if n.startswith("Sam Carter")}
    assert sum(sams.values()) == 34
    assert sorted(sams.values()) in ([34], [14, 20])
    if len(sams) == 1:
        assert "Sam Carter" in run.said and "2 Contacts cards" in run.said
    assert direct["Ana Castellan"] == 14, "one person with a phone and an email is one person"
    assert run.stats["total_contacts"] == len(sams) + 1


# -- no address book at all ----------------------------------------------------------------------------------

@named_run
def no_contacts(folder):
    m = FakeMac(me_card=False)
    a, b, short = m.stranger("+12025550101"), m.stranger("friend@example.org"), Person("code", ["54321"], False)
    ca, cb, cs = m.direct(a), m.direct(b), m.direct(short, "unnamed")
    wrote = m.group("Lake House", [a, b])
    m.cards = []
    silent = m.group("Quiet Room", [a, b], fate="unknown_group")
    for i in range(10):
        m.send(ca, (ME, a)[i % 2], m.local(2026, 2, 1 + i), "still counts")
        m.send(cb, (ME, b)[i % 2], m.local(2026, 2, 1 + i, 15), "me as well")
        m.send(cs, (ME, short)[i % 2], m.local(2026, 2, 1 + i, 16), "code request")
        m.send(wrote, (ME, a, b)[i % 3], m.local(2026, 2, 1 + i, 17), "group without names")
        m.send(silent, (a, b)[i % 2], m.local(2026, 2, 1 + i, 18), "never answered")
    m.check()
    folder.mkdir(parents=True, exist_ok=True)
    m.write(folder / "home", address_book=False)
    return run_main(folder, mac=m, home=folder / "home")


@pytest.mark.runs("no_contacts")
def test_it_works_without_access_to_contacts(ran):
    run = ran["no_contacts"].ok()
    assert run.stats["total_messages"] == run.expected["total"] == 30
    assert run.stats["direct"]["people"] == 2
    assert set(run.messages.loc[~run.messages["is_group"], "contact_name"]) == {"Unsaved ·0101", "Unsaved email"}
    assert [g["name"] for g in run.stats["group"]["top"]] == ["Lake House"]
    assert "contacts" in run.said.lower() or "address book" in run.said.lower(), "it has to say that names are missing"
