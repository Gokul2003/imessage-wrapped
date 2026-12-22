"""Reactions that arrive as ordinary text (from Android phones and over SMS) and messages that only
look like one."""
import pytest

import config
import extract
from fakemac import ME, OBJ, FakeMac

REACTIONS = [
    "Liked “see you there”", "Loved “ok”", "Laughed at “that soup was excellent”", "Emphasized “tent or cabin?”",
    "Disliked “see you there”", "Questioned “ok”", 'Liked "see you there"', "Reacted 😍 to “see you there”",
    "Reacted 👍🏽 to “see you there”", "Reacted 👨‍👩‍👧 to “ok”", "Removed a heart from “ok”", "Removed a like from “see you there”",
    "Removed an exclamation from “ok”", "Removed a question mark from “ok”", "Liked “two\nlines”", "Loved “she said “hi” to me”",
    "Liked “%s”" % ("a long story " * 40).strip(), "Loved “”",
    # Google Messages: just the emoji, with invisible spaces around the parts
    "\u200a\u200b👍\u200b to \u200a“see you there”\u200a", "👍 to “ok”", "👍🏽 to “ok”", "❤️ to “ok”", "‼️ to “two\nlines”",
    "\u200b1️⃣\u200b to “ok”", "Reacted with 🔥 to “ok”", "\u200bLiked “ok”", " Loved “ok”",
    # to a picture: no quote to show
    "Loved 2 images", "Liked a contact card",
    "Liked an image", "Loved an image", "Laughed at a movie", "Emphasized an attachment",
]
MESSAGES = [
    "Liked it a lot", "Loved that movie", "Laughed at myself today", "Questioned everything today", "Emphasized the wrong word",
    "Reacted badly to the news", "Removed the old tires", "Liked", "loved “ok”", "I Liked “see you there”",
    "Loved “Titanic” so much", "Disliked “Cats”, sorry", "Loved an image of the lighthouse you sent",
    "“see you there”", "Liked: “see you there”", OBJ + "Liked the view", "I said 👍 to “ok”", "👍 to that", "👍 to “ok”, right?",
    "back to “normal”", "$ to “euro”", "5 to “ten”", "Loved 2 of them", "👍", "“ok” to “fine”",
]


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    m = FakeMac()
    ana, ben = m.saved("Ana", "Castellan", "+12025550101"), m.saved("Ben", "Okoro", "+12025550102")
    chats = [m.direct(ana), m.group("Lake House", [ana, ben])]
    ids, minute = {}, 0
    for text in REACTIONS + MESSAGES:
        for convo in chats:
            for sender, how in ((ana, "text"), (ME, "blob")):
                minute += 1
                at = m.local(2026, 4, 1 + minute // 600, 8 + minute // 60 % 10, minute % 60)
                ids.setdefault(text, []).append(m.send(convo, sender, at, text, 0, service="SMS", how=how).id)
    before = config.CHAT_DB_PATH
    config.CHAT_DB_PATH = m.write_chat_db(tmp_path_factory.mktemp("tapbacks") / "chat.db")
    try:
        rows = set(extract.extract_messages()["message_id"])
    finally:
        config.CHAT_DB_PATH = before
    return {text: [i in rows for i in v] for text, v in ids.items()}


@pytest.mark.parametrize("text", REACTIONS, ids=lambda t: ascii(t[:40]))
def test_reactions_do_not_count(kept, text):
    assert kept[text] == [False] * 4                # direct and group, received and sent


@pytest.mark.parametrize("text", MESSAGES, ids=lambda t: ascii(t[:40]))
def test_look_alikes_count(kept, text):
    assert kept[text] == [True] * 4
