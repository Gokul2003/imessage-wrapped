# iPhone app: design

The story of `./wrapped`, as an app. You open it, it finds your Mac, it plays.

## In short

- **An iPhone app cannot read your messages.** iOS has no permission for it, so there is nothing to ask for. The Mac can, and it already counts everything.
- So the Mac counts, and the phone gets the finished numbers: about 4 KB of JSON plus small photos. No message text goes over, apart from the phrases, emoji and names that the story shows.
- They talk directly to each other over the local network, encrypted. There is no server, no account and no Shortcut.
- The app is SwiftUI without any third-party code. All 17 cards are drawn natively.

## What using it is like

First time:

1. On the Mac: `./wrapped --iphone`. It counts, then says it is ready for the phone.
2. On the iPhone: open Wrapped, tap **Get my Wrapped**, tap **Allow** when iOS asks about the local network.
3. The phone shows six digits. Type them on the Mac.
4. The story plays.

From then on the story is on the phone. The app opens straight into it, also without the Mac and without a network. **Get new numbers** in the menu repeats steps 1 to 4, without the permission.

"See an example first" plays the whole story with invented people, so the app can be tried without a Mac.

## Why the phone cannot do it alone

Checked against the iOS 27.3 SDK and Apple's documentation in December 2026:

| Way in | What it gives | Why it is not enough |
| --- | --- | --- |
| Messages framework (iMessage apps) | Random IDs for the people in the open chat, and messages the app itself sends | No history |
| MessageUI | A window to write a message | Nothing can be read |
| Message filters (IdentityLookup) | New SMS from unknown senders | No iMessage, no history |
| Default messaging app, TelephonyMessagingKit | SMS, MMS and RCS, in the EU | No iMessage, no history |
| Screen Time | Minutes and notifications per app, for about a month | Not per person |
| SensorKit | Message counts | Only for research studies that Apple approves |
| Shortcuts: "Find Messages" | Messages, a few hundred at a time | See below |
| Apple's data export | Account data | Leaves out the content of messages |
| `sms.db` in a phone backup | Everything | Only a computer can read it, and it is slow and fragile |

### Shortcuts

Several apps go this way, because it needs no Mac. We do not, and not only because it was asked for: their own pages and reviews speak of 15 to 30 minutes for one year, several permission prompts, about 500 messages per search and no reliable way to tell who sent a message.

## How others do it

| Route | Examples | What we take from it |
| --- | --- | --- |
| Shortcut on the phone | [Bubble Wrapped](https://bubblewrap.chat/imessage-wrapped-iphone), [Misento](https://misento.app/iphone), [Unbubble](https://github.com/justlayme/unbubble), [Group Chat Recap](https://groupchatrecap.com) | Nothing: this is what we avoid |
| The Mac counts | [text-wrapped](https://github.com/nathancoleman/text-wrapped), [loose-ends](https://github.com/alexisgu1/loose-ends), [relay-imessage](https://github.com/Alex-Wengg/relay-imessage), [ChatRecap](https://hochipants.github.io/wrapped-downloads/mac-setup/) | The idea. text-wrapped (MIT) is the closest: a small JSON file from the Mac to the phone over Bonjour and TLS |
| A backup on a computer | [imessage-exporter](https://github.com/ReagentX/imessage-exporter) | Nothing: hours instead of minutes |
| Screenshots of chats | several App Store apps | Nothing: a few messages, not a year |

No code was copied. ChatRecap asks for a code of 12 characters. Six digits are enough here: they are no secret, and nobody can try many of them, see "Is it safe".

**The price:** somebody without a Mac cannot use it. The first screen says so.

## Parts

```
Mac                                         iPhone
./wrapped --iphone
  main.py         counts                    App/       which screen shows, the saved story
  story/data.py   the story as data (S) ->  Model/     reads it, leaves out what is missing
  story/shell.py  the page for the Mac      Player/    moves through the cards
  iphone.py       gives S to the phone  ->  Connect/   finds the Mac, shows the number
                                            Cards/     one file per card
                                            Design/    colors, type, bubbles, motion
```

`S` is the contract between the two. The phone shows these numbers and never works out its own, so the page on the Mac and the app cannot disagree. Everything in `S` is optional: a card without data is left out, and so is a part that cannot be read. An older app can therefore play the story of a newer Mac.

## The hand-off

One connection, plain lines of text inside TLS:

```
iPhone                                      Mac
                                            announces _imsg-wrapped._tcp with Bonjour
connects, notes the certificate
WRAPPED/1                              ->
                                       <-   PROMISE sha256(certificate, random value of the Mac)
RANDOM (its own random value)          ->
                                       <-   RANDOM (the value it promised)
checks the promise
shows six digits                            works out the same six digits
                                            the person types what the phone shows
                                       <-   STORY length sha256, then the JSON
saves it
GOT                                    ->   "Done", the door closes
```

The digits come from the certificate and both random values. The certificate is made for this one run with the `openssl` of macOS, and its key is thrown away afterwards. On the Mac everything is Python's standard library and what macOS brings along, so there is nothing new to install.

Both sides also offer the direct link between two devices that AirDrop uses. It is meant for networks that keep their devices apart, as in hotels and universities. It is a bonus and not a promise: with Python on the Mac it needs a setting that Apple does not document, and it could not be tried with a real iPhone yet.

When something goes wrong, the phone says what to do and has one button: permission is off (opens Settings), the connection was lost, the number was not typed, or the versions do not match.

### Is it safe

- **Somebody listening on the Wi-Fi** sees that a Mac offers a story, the name of that Mac, and how big the story is. The content is encrypted.
- **Somebody else's phone** can connect, but it shows a different number. Only the phone whose number was typed gets the story. After five wrong numbers the door closes.
- **Somebody standing in between** has their own certificate, so the phone and the Mac arrive at different numbers. They cannot search for a match either: the Mac's value is promised before the phone's is known, the phone's is sent before the Mac's is revealed, and the Mac gives out only 40 numbers per run. What remains is 40 chances in a million.
- **The number protects who gets the story, not who sent it.** Somebody on the same network could put an invented story on your phone while it is looking for your Mac. They would learn nothing from it. The phone shows the name of the Mac it found.
- **On the Mac** the door is only open while `./wrapped --iphone` runs, and for one phone.
- **On the phone** the story is one file. iOS keeps it encrypted while the phone is locked, it is in no backup, and "Delete from this iPhone" removes it. The app switcher shows a plain cover instead of names.

### Why a number, and why typed on the Mac

- **A QR code** in the terminal, scanned with the Camera app, would save the typing, and a prototype worked in the simulator. But it starts outside the app, it needs a terminal window that draws the code cleanly, and Apple does not say that the Camera opens links of this kind. It can be added next to the number later: the server on the Mac stays the same.
- **"Is this the same number? Yes / No"** invites pressing Yes without looking. Typing cannot be done without looking.
- **A number on the Mac, typed on the phone,** would have to be a secret, and six digits are too few for one: whoever stands in between can try them all in seconds. The number here is no secret. It only has to be the same on both screens.

## The player

It behaves like stories elsewhere: tap for the next card, tap on the left for the one before, swipe, hold to stop. Cards move on by themselves after 8 or 9 seconds. The first one waits for a tap, and the one that asks a question waits for the answer.

With VoiceOver nothing moves on by itself. Every card is read out as one text, and the header has buttons for the next card and the one before.

**Every card is a function of three things: the story, the space it has, and the seconds since it appeared.** Nothing else is stored, apart from the answer to the question, and no animation runs on its own. That gives us, without extra work:

- holding a finger on the card freezes it in the middle of a move, and it goes on from there;
- Reduce Motion, screenshots and the picture to share simply ask for the end of time;
- any moment of any card can be drawn on the Mac, without a simulator: `ios/Tools/render_cards.sh`.

A move changes the state at once and the slide only follows, so quick taps never wait for an animation.

Each card fills the screen of a phone. On the iPhone Duo, closed or open, it is a tall card beside the camera and the clock. Sizes come from the space and from the measured width of the text, so long names and big numbers fit instead of being cut off.

## What is tested

| What | How |
| --- | --- |
| Reading the story, the words, the player's clock, saving and deleting | `ios/WrappedTests`, also without a simulator: `swift test --package-path ios` |
| Taps, swipes, holding, pause, every card in order, the connection screens | `ios/WrappedUITests` |
| The Mac's half of the hand-off: wrong numbers, two phones, hanging up, other versions | `tests/test_iphone.py` |
| Both halves together, over Bonjour, up to deleting the story | `ios/Tools/try_handoff.py` |
| The app knows every part of the story, and its example is a story of today | `tests/test_ios_app.py` |
| Both sides know the same words and arrive at the same number | the same example values in `test_iphone.py` and `GreetingTests.swift` |

All people and numbers in the tests and in the example are invented.

## Left out on purpose

- **A window on the Mac.** For now the Mac's half is a Terminal command. A Mac app can take it over with one button: it only has to announce `_imsg-wrapped._tcp`, speak the lines above and send the same `S`. The iPhone app would not change.
- **AirDrop as a way to send the story.** It works without a common network, but the file lands in the Files app and has to be opened from there.
- **Sync in the background.** It would keep a program with access to all messages running all the time.
- **iCloud.** It needs a paid developer account and puts the story on a server.
- **iPad and landscape.** The cards are made for a tall screen.
