"""Message by message: the right rows are kept, in the right conversation, at the right local time."""
from collections import Counter, defaultdict

import pytest

from checks import base, check_groups, is_group_label, people_of

pytestmark = pytest.mark.runs("demo_all")


def missing(value):
    """None in the file; pandas 3 reads it back as NaN."""
    return value is None or value != value


@pytest.fixture(scope="module")
def run(ran):
    return ran["demo_all"].ok()


@pytest.fixture(scope="module")
def ledger(run):
    return {r.id: r for r in run.mac.rows}


@pytest.fixture(scope="module")
def kept(run, ledger):
    """ledger row -> row of messages.parquet. Of a message that was sent again over another service
    either copy may be the one that is kept."""
    first = {r.id: r.same_as or r.id for r in ledger.values()}
    table = run.messages
    assert table["message_id"].is_unique
    out = {}
    for row in table.to_dict("records"):
        key = first[int(row["message_id"])]
        assert key not in out, "both copies of a re-sent message are counted: %s" % ledger[key].tag
        out[key] = row
    return out


def test_exactly_the_right_rows(run, ledger, kept):
    want = set(run.expected["ids"])
    wrong = Counter(("counted", ledger[i].tag) for i in set(kept) - want) + Counter(("missing", ledger[i].tag) for i in want - set(kept))
    assert not wrong


def test_direct_or_group(ledger, kept):
    wrong = Counter(ledger[i].tag for i, row in kept.items() if bool(row["is_group"]) != (ledger[i].convo.kind == "group"))
    assert not wrong


def test_sent_or_received(ledger, kept):
    assert not Counter(ledger[i].tag for i, row in kept.items() if bool(row["is_from_me"]) != ledger[i].from_me)


def test_text(ledger, kept):
    clean = lambda s: (s or "").replace("\ufffc", "").strip()
    assert not Counter(ledger[i].tag for i, row in kept.items() if clean(row["text"]) != clean(ledger[i].text))


def test_local_time(ledger, kept):
    wrong = Counter()
    for i, row in kept.items():
        t = ledger[i].local
        if (row["year"], row["hour"], str(row["date"])[:10], row["day_of_week"]) != (t.year, t.hour, t.date().isoformat(), t.weekday()):
            wrong[ledger[i].tag] += 1
    assert not wrong


def test_one_conversation_one_key(ledger, kept):
    """chat_key splits the messages exactly as the generator's conversations do. A person with several
    addresses may have several keys, but never shares one."""
    groups_of_key, keys_of_group = defaultdict(set), defaultdict(set)
    for i, row in kept.items():
        convo = ledger[i].convo
        groups_of_key[row["chat_key"]].add(convo.key)
        keys_of_group[convo.key].add(row["chat_key"])
    assert not [v for v in groups_of_key.values() if len(v) > 1], "different conversations share a key"
    split = {k: len(v) for k, v in keys_of_group.items() if k.startswith("group:") and len(v) > 1}
    assert not split, "one group is split into several"


def test_names_in_direct_chats(ledger, kept):
    wrong = Counter()
    for i, row in kept.items():
        if ledger[i].convo.kind == "direct":
            if base(str(row["contact_name"])) != ledger[i].convo.person.label or not missing(row["group_name"]):
                wrong[(ledger[i].tag, ledger[i].convo.person.label)] += 1
    assert not wrong


def test_senders_in_groups(ledger, kept):
    """Received: the sender, or nobody when the sender is not in Contacts. Sent: nobody."""
    wrong = Counter()
    for i, row in kept.items():
        r = ledger[i]
        if r.convo.kind == "group":
            want = r.sender.label if r.sender and r.sender.saved else None
            if (None if missing(row["contact_name"]) else row["contact_name"]) != want:
                wrong[(r.tag, r.convo.name)] += 1
    assert not wrong


def test_group_names(run, ledger, kept):
    want = {g["total"]: g for g in run.expected["groups"]}
    names = defaultdict(set)
    totals = Counter()
    for i, row in kept.items():
        if row["is_group"]:
            names[ledger[i].convo.key].add(row["group_name"])
            totals[ledger[i].convo.key] += 1
    for key, shown in names.items():
        assert len(shown) == 1 and is_group_label(next(iter(shown)), want[totals[key]]), (key, shown)


def test_sum_over_people_and_groups(run, kept):
    table = run.messages
    direct, group = table[~table["is_group"]], table[table["is_group"]]
    people = direct.groupby("contact_name")["is_from_me"].agg(["size", "sum"])
    assert Counter((base(n), int(a), int(s), int(a - s)) for n, a, s in people.itertuples()) == people_of(run.expected)
    chats = group.groupby("chat_key").agg(name=("group_name", "first"), n=("is_from_me", "size"), sent=("is_from_me", "sum"))
    assert not check_groups([(r.name, int(r.n), int(r.sent), int(r.n - r.sent)) for r in chats.rename_axis(None).itertuples(index=False)],
                            run.expected["groups"])


def test_sum_over_years_and_hours(run):
    table = run.messages
    assert {str(y): int(n) for y, n in table.groupby("year").size().items()} == {y: v["total"] for y, v in run.expected["years"].items()}
    assert [int((table["hour"] == h).sum()) for h in range(24)] == run.expected["hours"]
    assert [int((table["day_of_week"] == d).sum()) for d in range(7)] == run.expected["weekdays"]
    assert sum(run.expected["hours"]) == run.stats["total_messages"]


@pytest.mark.runs("demo_2026", "demo_2025")
def test_years_add_up_to_all_time(run, ran):
    """The yearly reports use the same messages as the all-time one, no more and no fewer."""
    for year in (2025, 2026):
        assert ran["demo_%d" % year].ok().stats["total_messages"] == int((run.messages["year"] == year).sum())
