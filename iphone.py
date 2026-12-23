"""Gives the story to the iPhone app over the local network. Only `./wrapped --iphone` uses this.

An iPhone app may not read messages, so the Mac counts and the phone gets the finished numbers: the same ones the
story page shows, with names and small pictures, and no messages. How it goes:

  1. The Mac opens a door on the local network and announces it with Bonjour.
  2. The app finds the door and connects over TLS. The certificate is made for this one run.
  3. Both sides work out a number of six digits from the certificate and two random values. The phone shows it.
  4. The person types it here. Only the phone that shows that number gets the story, then the door closes.

Somebody else on the same Wi-Fi sees that a door is open, and nothing more. If they stand between the two devices, the
phone shows another number than the Mac expects. They cannot steer it either: each side has to commit itself before it
sees what the other one chose. Nor can they knock until a number fits: only a few are given out.
docs/plans/2026-12-22-iphone-app-design.md explains why it is done this way.
"""
import contextlib
import ctypes
import hashlib
import hmac
import json
import os
import re
import secrets
import select
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

from config import WrappedError

SERVICE = "_imsg-wrapped._tcp"      # also in ios/Config/Info.plist
GREETING = "WRAPPED/1"              # the number goes up when an older app could not read the story any more
VISITORS = 8                        # connections at the same time
NUMBERS = 40                        # given out before the door closes: each one is a chance in a million for a stranger
TRIES = 5                           # wrong numbers before the door closes
PATIENCE = 15 * 60                  # seconds a phone may wait for its number to be typed

# Also reach a phone directly, the way AirDrop does, on a Wi-Fi that keeps its devices apart. Python has no names for these.
WITH_AIRDROP_LINK = 0x100000        # kDNSServiceFlagsIncludeAWDL, for the announcement
SO_RECV_ANYIF = 0x1104              # the same for the connection
NOT_ALLOWED = -65570                # kDNSServiceErr_PolicyDenied


def number_for(certificate, phone, mac):
    """The six digits. The app works them out in the same way (ios/Wrapped/Connect/Greeting.swift)."""
    mixed = hashlib.sha256(b"imessage-wrapped number" + certificate + phone + mac).digest()
    return "%06d" % (int.from_bytes(mixed[:8], "big") % 1_000_000)


def promise_for(certificate, mac):
    """Sent before the phone tells its random value: the Mac cannot change its own any more."""
    return hashlib.sha256(b"imessage-wrapped promise" + certificate + mac).hexdigest()


def _tls():
    """A TLS context with a new key and certificate, and the SHA-256 of the certificate. Nothing of it stays on the disk."""
    with tempfile.TemporaryDirectory(prefix="wrapped-") as folder:      # only this user can look into it
        key, certificate, settings = (os.path.join(folder, name) for name in ("key", "certificate", "settings"))
        with open(settings, "w", encoding="ascii") as f:
            f.write("[req]\ndistinguished_name = dn\n[dn]\n")
        # Its own settings, whatever this Mac has set up for OpenSSL
        environment = {k: v for k, v in os.environ.items() if not k.startswith(("OPENSSL", "SSL_"))}
        for command in (["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", key],
                        ["req", "-new", "-x509", "-sha256", "-config", settings, "-key", key, "-days", "2", "-subj", "/CN=iMessage Wrapped",
                         "-out", certificate]):
            subprocess.run(["/usr/bin/openssl"] + command, check=True, env=environment,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certificate, key)
        with open(certificate, encoding="ascii") as f:
            return context, hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).digest()


class _Announcement:
    """Bonjour, through the functions macOS has for it. It ends with `close`, or with this process."""

    def __init__(self, port):
        mac = ctypes.CDLL(None)
        reply = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p)
        mac.DNSServiceRegister.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_char_p,
                                           ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_char_p, reply, ctypes.c_void_p]
        mac.DNSServiceRefSockFD.argtypes = mac.DNSServiceProcessResult.argtypes = mac.DNSServiceRefDeallocate.argtypes = [ctypes.c_void_p]
        mac.DNSServiceRefDeallocate.restype = None
        answers = []
        self._reply = reply(lambda ref, flags, error, *rest: answers.append(error))     # has to live as long as the announcement
        self._mac, self._ref = mac, ctypes.c_void_p()
        # No name: macOS uses the name of the computer, and picks another one if two are called the same
        error = mac.DNSServiceRegister(ctypes.byref(self._ref), WITH_AIRDROP_LINK, 0, None, SERVICE.encode(), None, None, socket.htons(port), 0, None, self._reply, None)
        if not error:
            end = time.monotonic() + 5
            while not answers and time.monotonic() < end:
                if select.select([mac.DNSServiceRefSockFD(self._ref)], [], [], 0.5)[0]:
                    mac.DNSServiceProcessResult(self._ref)
            error = answers[0] if answers else 0
        if error == NOT_ALLOWED:
            raise WrappedError("Your terminal app may not use the local network, so your iPhone cannot find this Mac. Turn it on in\n"
                               "System Settings > Privacy & Security > Local Network, then try again.")
        if error:
            raise WrappedError(f"This Mac could not announce itself to your iPhone (Bonjour error {error}). Try again.")

    def close(self):
        self._mac.DNSServiceRefDeallocate(self._ref)


class _Visitor:
    """One phone at the door, in a thread of its own."""

    def __init__(self, door, connection):
        self.number, self.has_it, self.gone = None, False, threading.Event()
        self._door, self._chosen, self._decided = door, False, threading.Event()
        threading.Thread(target=self._stay, args=(connection,), daemon=True).start()

    def decide(self, chosen):
        self._chosen = chosen
        self._decided.set()

    def _stay(self, connection):
        try:
            connection.settimeout(10)
            with self._door.tls.wrap_socket(connection, server_side=True) as wire:
                self._talk(wire, wire.makefile("rwb"))
        except (OSError, ValueError):       # hung up, or not our app
            pass
        finally:
            connection.close()
            self._door.leave(self)
            self.gone.set()

    def _talk(self, wire, stream):
        def tell(text, more=b""):
            stream.write(text.encode("ascii") + b"\n" + more)
            stream.flush()

        door = self._door
        if stream.readline(100).strip().decode("ascii") != GREETING:
            return tell("VERSION " + GREETING)
        if not door.has_a_number():
            return tell("NO")
        mac = secrets.token_bytes(16)
        tell("PROMISE " + promise_for(door.certificate, mac))
        phone = re.fullmatch(rb"RANDOM ([0-9a-f]{32})\n", stream.readline(100))
        if not phone:
            return
        tell("RANDOM " + mac.hex())
        self.number = number_for(door.certificate, bytes.fromhex(phone[1].decode("ascii")), mac)
        door.on_arrival()
        end = time.monotonic() + PATIENCE
        while not self._decided.wait(0.3):
            # The phone has nothing to say until the number is typed: if something comes, it hung up
            if time.monotonic() > end or select.select([wire], [], [], 0)[0]:
                return
        if not self._chosen:
            return tell("NO")
        wire.settimeout(30)
        tell("STORY %d %s" % (len(door.story), hashlib.sha256(door.story).hexdigest()), door.story)
        self.has_it = stream.readline(100).strip() == b"GOT"


class Door:
    """Lets phones on the local network connect, and gives the story to the one the person chose."""

    def __init__(self, story, on_arrival=lambda: None, announce=True, host="::"):
        self.story, self.on_arrival = story, on_arrival
        self._visitors, self._lock, self._closed = [], threading.Lock(), threading.Event()
        self._numbers = 0
        try:
            self.tls, self.certificate = _tls()
            self._socket = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
            if ":" in host:
                self._socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)      # IPv4 too
                with contextlib.suppress(OSError):      # only a second way in, the common Wi-Fi is enough
                    self._socket.setsockopt(socket.SOL_SOCKET, SO_RECV_ANYIF, 1)
            self._socket.bind((host, 0))
            self._socket.listen(VISITORS)
            self._socket.settimeout(0.5)
        except (OSError, subprocess.SubprocessError) as e:
            raise WrappedError(f"This Mac could not open a connection for your iPhone ({e}).") from e
        self.port = self._socket.getsockname()[1]
        self._announcement = _Announcement(self.port) if announce else None
        threading.Thread(target=self._welcome, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        self._closed.set()
        if self._announcement:
            self._announcement.close()
        with self._lock:
            rest = list(self._visitors)
        for visitor in rest:
            visitor.decide(False)
        for visitor in rest:
            visitor.gone.wait(2)        # so that they hear it before this program ends

    def _welcome(self):
        with self._socket:
            while not self._closed.is_set():
                try:
                    connection = self._socket.accept()[0]
                except socket.timeout:
                    continue
                except OSError:
                    return
                with self._lock:
                    if len(self._visitors) < VISITORS:
                        self._visitors.append(_Visitor(self, connection))
                    else:
                        connection.close()

    def leave(self, visitor):
        with self._lock:
            if visitor in self._visitors:
                self._visitors.remove(visitor)

    def has_a_number(self):
        """For one more phone. Every question counts."""
        with self._lock:
            self._numbers += 1
            return self._numbers <= NUMBERS

    def has_run_out(self):
        with self._lock:
            return self._numbers > NUMBERS

    def is_waiting(self):
        with self._lock:
            return any(v.number for v in self._visitors)

    def give_to(self, number):
        """Give the story to the phone that shows `number`. None: no phone shows it. False: it did not arrive."""
        with self._lock:
            chosen = [v for v in self._visitors if v.number and hmac.compare_digest(v.number, number)]
        if len(chosen) != 1:
            return None
        chosen[0].decide(True)
        chosen[0].gone.wait(60)
        return chosen[0].has_it


def send(story, ask=input, announce=True, host="::"):
    """Wait for the iPhone and give it `story` (the S of story/data.py). Raises WrappedError when it does not work out."""
    prompt = "Number on the iPhone: "

    def arrival():
        # The prompt is already on the screen: put the news in front of it
        if sys.stdout.isatty():
            sys.stdout.write("\r\033[KYour iPhone is here.\n" + prompt)
            sys.stdout.flush()

    print("\nNow your iPhone. It has to be on the same Wi-Fi as this Mac.\n"
          "  1. Open the Wrapped app and tap \"Got a Mac?\", or \"Get it from a Mac\" in its menu.\n"
          "     If it asks about your local network, tap Allow.\n"
          "  2. Type the number it shows here.\n")
    wrong = 0
    with Door(json.dumps(story, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), arrival, announce, host) as door:
        while True:
            try:
                # Also the digits of a Japanese or an Arabic keyboard
                number = "".join(str(int(c)) for c in ask(prompt) if c.isdecimal())
            except EOFError:
                raise WrappedError("The number has to be typed, so start this in a terminal window.") from None
            has_it = door.give_to(number) if len(number) == 6 else None
            if has_it:
                print("\nDone. Your Wrapped is on your iPhone.")
                return
            if has_it is False:
                print("It did not arrive. Your iPhone says why. Tap Try again there, then type the new number.")
            elif door.has_run_out():
                raise WrappedError("Too many devices have asked for your Wrapped, so nothing was sent. Run it again for new numbers.")
            elif not door.is_waiting():
                print("No iPhone has reached this Mac yet. Both need the same Wi-Fi, a VPN has to be off, and the app needs\n"
                      "Settings > Apps > Wrapped > Local Network turned on.")
            elif len(number) != 6:
                print("The number has six digits.")
            else:
                wrong += 1
                if wrong == TRIES:
                    raise WrappedError("That was not the number on your iPhone, so nothing was sent. Run it again for a new one.")
                print("That is not the number on your iPhone. Try once more.")
