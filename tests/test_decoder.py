"""attributedBody: most messages on a modern Mac have their text only in there."""
import pytest

from extract import decode_attributed_body
from fakemac import OBJ, typedstream

LENGTHS = [0, 1, 5, 126, 127, 128, 129, 255, 256, 300, 32767, 32768, 65535, 65536, 70000]
TEXTS = {
    "emoji": "see you 😀👨‍👩‍👧🇳🇴",
    "right to left": "نلتقي عند الجسر",
    "japanese": "駅で会おう",
    "accents": "cre\u0301me brûlée",
    "photo": OBJ,
    "photo with text": OBJ + "sunset",
    "newlines": "one\ntwo\r\n\tthree\n",
    "looks like the archive itself": "NSString + NSObject \x84\x01+ NSDictionary",
    "plus signs": "+++ 1+1=2 +++",
}


@pytest.mark.parametrize("mutable", [False, True])
@pytest.mark.parametrize("size", LENGTHS)
def test_every_length(size, mutable):
    text = "x" * size
    assert (decode_attributed_body(typedstream(text, mutable)) or "") == text


@pytest.mark.parametrize("mutable", [False, True])
@pytest.mark.parametrize("name", TEXTS)
def test_every_kind_of_text(name, mutable):
    assert decode_attributed_body(typedstream(TEXTS[name], mutable)) == TEXTS[name]


@pytest.mark.parametrize("char", ["é", "—", "駅", "😀"])
def test_the_length_is_in_bytes_not_characters(char):
    for n in range(20, 140):
        assert decode_attributed_body(typedstream(char * n)) == char * n


def test_our_archives_are_what_macos_writes():
    """The generator's archives compared with Apple's own archiver, byte for byte."""
    foundation = pytest.importorskip("Foundation")
    part = {"__kIMMessagePartAttributeName": foundation.NSNumber.numberWithInt_(0)}
    for mutable, cls in ((False, foundation.NSAttributedString), (True, foundation.NSMutableAttributedString)):
        for text in ["x" * n for n in LENGTHS if n] + list(TEXTS.values()):
            real = bytes(foundation.NSArchiver.archivedDataWithRootObject_(cls.alloc().initWithString_attributes_(text, part)))
            assert typedstream(text, mutable) == real, (mutable, len(text), text[:20])
            assert decode_attributed_body(real) == text


@pytest.mark.parametrize("blob", [None, b"", b"\x00", b"NSString", b"NSString\x01\x94\x84\x01+", b"bplist00\xd4\x01",
                                  typedstream("hello")[:60], b"\xff" * 500])
def test_damaged_archives_do_not_stop_the_run(blob):
    assert isinstance(decode_attributed_body(blob), (str, type(None)))


def test_every_cut_of_an_archive_is_survived():
    blob = typedstream("a fairly ordinary message 😀" * 8)
    for n in range(len(blob)):
        assert isinstance(decode_attributed_body(blob[:n]), (str, type(None)))
