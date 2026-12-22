"""Phone numbers are written in many ways on contact cards. Each pair below gets a real two-way chat,
and the whole program has to put the right name on it."""
import pytest

from checks import base
from conftest import named_run, run_main
from fakemac import ME, FakeMac, Person

# how the card has it, how Messages has it
SAME = [
    ("(202) 555-0120", "+12025550120"),
    ("202.555.0121", "+12025550121"),
    ("1 202 555 0122", "+12025550122"),
    ("+1 (202) 555-0123", "2025550123"),
    ("2025550124", "12025550124"),
    ("202-555-0125 ext. 9", "+12025550125"),
    ("+1\u00a0202\u00a0555\u00a00126", "+12025550126"),                       # no-break spaces
    ("\u202a+1 (202) 555-0127\u202c", "+12025550127"),                         # invisible marks from copy and paste
    ("001 202 555 0128", "+12025550128"),
    ("011 44 7700 900120", "+447700900120"),
    ("07700 900121", "+447700900121"),
    ("+44 7700 900122", "+447700900122"),
    ("+44 (0)7700 900123", "+447700900123"),
    ("0044 7700 900124", "+447700900124"),
    ("7700 900125", "+447700900125"),
    ("07700900126", "07700900126"),
    ("+447700900127", "07700900127"),
    ("٠٧٧٠٠ ٩٠٠١٢٨", "+447700900128"),                                          # Arabic digits
    ("0491 570 006", "+61491570006"),                                          # reserved for drama: Australia,
    ("06 39 98 00 01", "+33639980001"),                                        # France,
    ("0171 3920001", "+491713920001"),                                         # Germany,
    ("070-174 06 05", "+46701740605"),                                         # Sweden
    ("9999 9999", "+4799999999"),                                              # eight digits, no leading 0 (Norway)
    ("8 (912) 555-01-29", "+79125550129"),                                     # Russia and Kazakhstan write 8
    ("+7 701 555 01 30", "87015550130"),                                       # for +7
    ("Mixed.Case@Example.com", "mixed.case@example.com"),
]
# saved numbers, and somebody else's number that ends in (nearly) the same digits
DIFFERENT = [
    (["202-555-0166"], "+14025550166"),                                        # same last nine digits, another area code
    (["212-555-0167"], "+13125550167"),
    (["202-555-0155", "302-555-0155"], "+14025550155"),                        # two people could be meant
    (["+44 7700 900140"], "+17700900140"),                                     # the same digits in another country
    (["8 (913) 555-01-41"], "+79125550141"),                                   # 8 for +7, but another number
    (["+8 912 555 01 43"], "+79125550143"),                                    # a country code that starts with 8
]


def _who(i):
    return "Person " + chr(65 + i)


@named_run
def phone_formats(folder):
    m = FakeMac()
    day = 0
    chats = []
    for i, (card, handle) in enumerate(SAME):
        phones, emails = ([], [card]) if "@" in card else ([card], [])
        m.card("Person", chr(65 + i), phones, emails, source=i % 3)
        chats.append(Person(_who(i), [handle]))
    for i, (cards, handle) in enumerate(DIFFERENT):
        for j, card in enumerate(cards):
            m.card("Wrong", "Name %s%d" % ("abcdefgh"[i], j), [card])
        chats.append(m.stranger(handle))
    for i, p in enumerate(chats):
        c = m.direct(p)
        for k in range(6 + i):                                                 # a different total for each
            m.send(c, (ME, p)[k % 2], m.local(2026, 1 + k // 20, 1 + k % 20, 10, i), "number check")
    return run_main(folder, mac=m)


def names_by_total(run):
    table = run.ok().messages
    return {int(n): sorted(set(g["contact_name"])) for n, g in table.groupby(table.groupby("chat_key")["chat_key"].transform("size"))}


@pytest.mark.runs("phone_formats")
@pytest.mark.parametrize("i", range(len(SAME)), ids=[ascii(h) + " as " + ascii(c) for c, h in SAME])
def test_same_number_written_differently(ran, i):
    assert names_by_total(ran["phone_formats"])[6 + i] == [_who(i)]


@pytest.mark.runs("phone_formats")
@pytest.mark.parametrize("i", range(len(DIFFERENT)), ids=[h for _, h in DIFFERENT])
def test_similar_numbers_are_not_mixed_up(ran, i):
    (label,) = names_by_total(ran["phone_formats"])[6 + len(SAME) + i]
    assert base(label) == "Unsaved ·" + DIFFERENT[i][1][-4:]


@pytest.mark.runs("phone_formats")
def test_nobody_is_lost(ran):
    run = ran["phone_formats"].ok()
    assert run.stats["total_messages"] == run.expected["total"]
    assert run.stats["total_contacts"] == len(SAME) + len(DIFFERENT)
