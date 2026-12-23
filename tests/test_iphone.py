"""./wrapped --iphone: who gets the story, and who does not. The iPhone is played by `Phone`, on this machine."""
import hashlib
import json
import re
import socket
import ssl
import threading
import time

import pytest

import iphone
from config import WrappedError

STORY = {"total": 7, "people": ["Zoë", "王小明"], "photos": {"Zoë": "data:image/jpeg;base64," + "A" * 200_000}}
HERE = {"announce": False, "host": "127.0.0.1"}


class Phone:
    """The app's half, written a second time and not taken from iphone.py. `number` is what its screen shows."""

    def __init__(self, port, greeting="WRAPPED/1"):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        self.wire = context.wrap_socket(socket.create_connection(("127.0.0.1", port), timeout=10))
        self.stream = self.wire.makefile("rwb")
        certificate = hashlib.sha256(self.wire.getpeercert(binary_form=True)).digest()
        self.first = self.ask(greeting)
        if self.first[0] != "PROMISE":
            return
        mine = bytes(range(16))
        mac = bytes.fromhex(self.ask("RANDOM " + mine.hex())[1])
        assert self.first[1] == hashlib.sha256(b"imessage-wrapped promise" + certificate + mac).hexdigest()
        mixed = hashlib.sha256(b"imessage-wrapped number" + certificate + mine + mac).digest()
        self.number = "%06d" % (int.from_bytes(mixed[:8], "big") % 1000000)

    def ask(self, line):
        self.tell(line)
        return self.hear()

    def tell(self, line):
        self.stream.write(line.encode() + b"\n")
        self.stream.flush()

    def hear(self):
        return self.stream.readline().decode().split()

    def take(self, confirm=True):
        """The story, or None when the Mac says no."""
        head = self.hear()
        if head[0] != "STORY":
            assert head == ["NO"]
            return None
        story = self.stream.read(int(head[1]))
        assert hashlib.sha256(story).hexdigest() == head[2]
        if confirm:
            self.tell("GOT")
        self.hang_up()
        return json.loads(story)

    def hang_up(self):
        self.stream.close()
        self.wire.close()


def other(number):
    return "%06d" % ((int(number) + 1) % 1000000)


@pytest.fixture
def door():
    with iphone.Door(json.dumps(STORY).encode(), **HERE) as d:
        yield d


@pytest.fixture
def sending(monkeypatch):
    """Runs `send` with a person who answers from a script: a function that gets the port and yields what is typed."""
    def run(script):
        ports, make = [], iphone.Door.__init__

        def remember(self, *args, **options):
            make(self, *args, **options)
            ports.append(self.port)
        monkeypatch.setattr(iphone.Door, "__init__", remember)
        answers = None

        def ask(prompt):
            nonlocal answers
            assert "iPhone" in prompt
            answers = answers or script(ports[0])
            try:
                return next(answers)
            except StopIteration:
                raise EOFError from None
        iphone.send(STORY, ask, **HERE)
    return run


def later(work):
    """Do it in the background; the returned function waits for its result."""
    results = []
    thread = threading.Thread(target=lambda: results.append(work()), daemon=True)
    thread.start()

    def result():
        thread.join(20)
        return results[0]
    return result


def test_the_phone_with_the_number_gets_the_story(sending, capsys):
    got = []

    def person(port):
        phone = Phone(port)
        got.append(later(phone.take))
        yield phone.number[:3] + " " + phone.number[3:]     # as the phone shows it, in two halves
    sending(person)
    assert got[0]() == STORY
    said = capsys.readouterr().out
    assert "same Wi-Fi" in said and "Get my Wrapped" in said and "Done. Your Wrapped is on your iPhone." in said


def test_a_typing_mistake_can_be_corrected(sending, capsys):
    def person(port):
        phone = Phone(port)
        yield other(phone.number)
        yield "12"
        got = later(phone.take)
        yield phone.number
        assert got() == STORY
    sending(person)
    said = capsys.readouterr().out
    assert "not the number on your iPhone" in said and "six digits" in said


def test_guessing_ends_soon(sending):
    phones = []

    def person(port):
        phones.append(Phone(port))
        while True:
            yield other(phones[0].number)
    with pytest.raises(WrappedError, match="nothing was sent"):
        sending(person)
    assert phones[0].take() is None


def test_nobody_can_knock_until_a_number_fits(sending, monkeypatch):
    """Somebody in between knows the number on the phone, and would try until the Mac expects the same one from them."""
    monkeypatch.setattr(iphone, "NUMBERS", 3)

    def person(port):
        phone, strangers = Phone(port), [Phone(port) for _ in range(4)]
        assert [s.first[0] for s in strangers] == ["PROMISE", "PROMISE", "NO", "NO"]
        if not refused:
            got = later(phone.take)         # who waited before still gets it
            yield phone.number
            assert got() == STORY
        yield other(phone.number)
    refused = False
    sending(person)
    refused = True
    with pytest.raises(WrappedError, match="Too many devices.*nothing was sent"):
        sending(person)


@pytest.mark.parametrize("zero", ["\uff10", "\u0660", "\u06f0", "\u0966"])
def test_the_digits_of_any_keyboard_will_do(sending, zero):
    def person(port):
        phone = Phone(port)
        got = later(phone.take)
        yield "".join(chr(ord(zero) + int(digit)) for digit in phone.number)
        assert got() == STORY
    sending(person)


def test_a_second_phone_gets_nothing(door):
    mine, stranger = Phone(door.port), Phone(door.port)
    assert mine.number != stranger.number
    got = later(mine.take)
    assert door.give_to(mine.number) is True and got() == STORY
    door.__exit__()
    assert stranger.take() is None


def test_the_number_is_new_every_time(door):
    """The phone always sends the same random value here, so the difference comes from the Mac."""
    assert len({Phone(door.port).number for _ in range(5)}) == 5


def test_the_mac_commits_itself_first(door):
    """The promise comes before the phone has said anything, and it fits what the Mac tells afterwards (see Phone)."""
    phone = Phone(door.port)
    assert re.fullmatch("[0-9a-f]{64}", phone.first[1])


def test_a_story_that_does_not_arrive(door):
    phone = Phone(door.port)
    got = later(lambda: phone.take(confirm=False))
    assert door.give_to(phone.number) is False and got() == STORY


def test_phones_that_hang_up_make_room(door):
    for _ in range(iphone.VISITORS):
        Phone(door.port).hang_up()
    end = time.monotonic() + 10
    while door.is_waiting() and time.monotonic() < end:
        time.sleep(0.05)
    assert not door.is_waiting()
    assert Phone(door.port).number


def test_not_more_phones_than_there_is_room_for(door):
    phones = [Phone(door.port) for _ in range(iphone.VISITORS)]
    with pytest.raises((OSError, IndexError)):
        Phone(door.port)
    assert len({p.number for p in phones}) == iphone.VISITORS


@pytest.mark.parametrize("greeting", ["WRAPPED/2", "GET / HTTP/1.1", ""])
def test_an_app_of_another_version_is_told(door, greeting):
    assert Phone(door.port, greeting).first == ["VERSION", "WRAPPED/1"]
    assert not door.is_waiting()


def test_what_is_not_the_app_is_ignored(door):
    with socket.create_connection(("127.0.0.1", door.port), timeout=10) as plain:
        plain.sendall(b"hello\n")
        try:
            answer = plain.recv(1000)
        except ConnectionResetError:
            answer = b""
    assert b"PROMISE" not in answer
    assert Phone(door.port).number


def test_without_a_phone_there_is_advice(sending, capsys):
    with pytest.raises(WrappedError, match="terminal window"):
        sending(lambda port: iter(["123456"]))
    said = capsys.readouterr().out
    assert "No iPhone has reached this Mac yet" in said and "Local Network" in said


def test_nothing_is_left_on_the_disk(tmp_path, monkeypatch):
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    context, certificate = iphone._tls()
    assert len(certificate) == 32 and not list(tmp_path.iterdir())


def test_the_openssl_settings_of_this_mac_do_not_matter(tmp_path, monkeypatch):
    (tmp_path / "broken").write_text("[not = a [settings file\n")
    monkeypatch.setenv("OPENSSL_CONF", str(tmp_path / "broken"))
    with iphone.Door(json.dumps(STORY).encode(), **HERE) as door:
        assert Phone(door.port).number


def test_known_numbers():
    """The same values are in ios/WrappedTests/GreetingTests.swift: both sides must agree on them."""
    certificate, phone, mac = bytes(range(32)), bytes(range(16)), bytes(range(16, 32))
    assert iphone.number_for(certificate, phone, mac) == "412741"
    assert iphone.promise_for(certificate, mac) == "37d8cb3cb0819bce628419e740aa7f667b0c77d7522a5f8ebd20ed8276e3e86a"


def test_the_app_knows_the_same_words():
    """The name of the service is in three places, and the greeting in two."""
    ios = iphone.__file__.replace("iphone.py", "ios/")
    with open(ios + "Wrapped/Connect/Greeting.swift", encoding="utf-8") as f:
        swift = f.read()
    with open(ios + "Config/Info.plist", encoding="utf-8") as f:
        info = f.read()
    assert '"%s"' % iphone.SERVICE in swift and "<string>%s</string>" % iphone.SERVICE in info
    assert '"%s"' % iphone.GREETING in swift
