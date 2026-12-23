# iPhone app: design

The story of `./wrapped`, as an app. You open it, it counts your year, it plays.

## In short

- **An iPhone app cannot read your messages.** iOS has no permission for it, so there is nothing to ask for. A shortcut can, when you let it.
- So the app comes with one shortcut. You add it once. It hands your messages to the app on the same phone, and the app counts them there. No Mac, no account, no server, no network.
- **Got a Mac? That is faster.** The Mac counts, and the phone gets the finished numbers in seconds, with photos.
- Both ways end in the same kind of story, by the same rules. What the phone cannot know is listed under [Counting on the phone](#counting-on-the-phone). The app is SwiftUI without any third-party code.

## What using it is like

**On the iPhone alone**, the first time:

1. Open Wrapped and tap **Make my Wrapped**, then **Open it**. Apple's page with the shortcut opens: tap **Add Shortcut** and go back.
2. The app starts by itself. iOS asks three times whether the shortcut may: tap the last button each time.
3. The months fill up, from this one back to January. As soon as the last 30 days are there, **Play it so far** plays them.
4. The rest comes in the meantime. You can leave the app: if you want, a notification says when it is ready, or that it stopped on the way.

**Count again** in the menu asks whether you mean it, then does all of this by itself. iOS asks nothing any more.

**With a Mac:**

1. On the Mac: `./wrapped --iphone`. It counts, then says it is ready for the phone.
2. On the iPhone: tap **Got a Mac? That's faster**, then **Allow** when iOS asks about the local network.
3. The phone shows six digits. Type them on the Mac. The story plays.

From then on the story is on the phone, and the app opens straight into it. "See an example first" plays the whole story with invented people, before anything is set up.

## Why a shortcut

Checked against the iOS 27.3 SDK, Apple's documentation and a simulator in December 2026:

| Way in | What it gives | Why it is not enough |
| --- | --- | --- |
| Messages framework (iMessage apps) | Random IDs for the people in the open chat, and messages the app itself sends | No history |
| MessageUI | A window to write a message | Nothing can be read |
| Message filters (IdentityLookup) | New SMS from unknown senders | No iMessage, no history |
| Default messaging app, TelephonyMessagingKit | SMS, MMS and RCS, in the EU | No iMessage, no history |
| Sharing selected messages (new in iOS 27.3) | Their texts | No names, no times |
| Screen recordings and screenshots, read by the phone | What was on the screen, without emoji | Somebody has to scroll through a year of every chat |
| Screen Time | Minutes and notifications per app, for about a month | Not per person |
| SensorKit | Message counts | Only for research studies that Apple approves |
| Apple's data export | Account data | Leaves out the content of messages |
| `sms.db` in a phone backup | Everything | Needs a computer |
| **Shortcuts: "Find Messages"** | **Text, time, sender and chat of every message** | **It does. It costs a few taps and some minutes** |

An app cannot bring this action along or add a shortcut by itself. That tap on **Add Shortcut** is the smallest step there is.

### How others do it

| Route | Examples | What we take from it |
| --- | --- | --- |
| Shortcut on the phone | [Bubble Wrapped](https://bubblewrap.chat/imessage-wrapped-iphone), [Unbubble](https://github.com/justlayme/unbubble), [Relay](https://github.com/Alex-Wengg/relay-imessage), [Misento](https://misento.app/iphone), [Group Chat Recap](https://groupchatrecap.com) | The way in. From Bubble Wrapped: steps of the app itself inside the shortcut, and playing the newest days first. From Unbubble: stretches that adapt to how busy a time was |
| The Mac counts | [text-wrapped](https://github.com/nathancoleman/text-wrapped), [loose-ends](https://github.com/alexisgu1/loose-ends), [ChatRecap](https://hochipants.github.io/wrapped-downloads/mac-setup/) | The faster way. text-wrapped (MIT) is the closest: a small JSON file from the Mac to the phone over Bonjour and TLS |
| A backup on a computer | [imessage-exporter](https://github.com/ReagentX/imessage-exporter) | Nothing: hours instead of minutes |
| Screenshots of chats | several App Store apps | Nothing: a few messages, not a year |

No code was copied. Some of these have no license or one that does not fit, so only facts about how iOS behaves were taken from them.

## Parts

```
On the iPhone alone
  the shortcut  ->  Reading/   what to look for next, and what came back
                    Counting/  whose message, which chats count, all numbers       -> Story

With a Mac
  main.py, story/data.py       the same numbers in Python
  iphone.py     ->  Connect/   finds the Mac, shows six digits, takes the story   -> Story

Story           ->  Model/     what a story is, and which cards it has
                    Player/    moves through the cards
                    Cards/     one file per card
                    Design/    colors, type, bubbles, motion
                    App/       which screen shows, the saved story
```

A `Story` is the `S` of `story/data.py`. The cards show its numbers and never work out their own, so they do not know where it came from. Everything in it is optional: a card without data is left out, and so is a part that cannot be read. An older app can therefore play the story of a newer Mac.

## The shortcut

**It is a loop and nothing else.** Everything that needs a decision is decided in the app. A mistake is therefore fixed with an update of the app, and nobody has to add the shortcut again.

```
Shortcut                                    App
StartReading (its version)              ->
                                        <-  the number of this run
again and again:
  NextPart                              ->
                                        <-  "read", "whole", "one", "rest" or "done"
  PartStart, PartEnd                    ->
                                        <-  two times
  Find Messages between them, newest first, at most 150
  KeepPart (dates, people, chats, texts, kinds: one text each)
                                        ->  saves it before it asks for more
```

`ios/Tools/make_shortcut.py` writes it. Its name, "Count my texts", stands in the questions of iOS and is how the app starts it, so it can never change. The five steps and their parameters cannot either: they are on other people's phones.

### What iOS makes difficult

All of this was seen in a simulator, with a stand-in for Messages that has the same fields:

| What iOS does | What we do |
| --- | --- |
| It asks once for every action that hands something over, and again when far more goes over than you allowed | Two such actions in all. The first search finds the most, so no later one is far bigger |
| Looking up names takes long, and four times as long for twice as many messages | About 100 messages at a time |
| Turning messages into text through a variable takes 40 times as long as doing it directly | Directly |
| A message without text (a photo) is missing in the list of texts, so the lists do not fit together | The app sees that by the count and asks for the messages as a whole (`whole`). If that does not fit either, one by one (`one`), which is slow |
| It stops a shortcut now and then, for example when memory runs out | Every stretch is on the disk before the next one is asked for. **Go on** continues there |
| It tells nobody that a shortcut stopped | After 90 seconds without a sign, or when iOS opens the app with an error, the app says so and offers one button. If you have left the app, a notification says it after three minutes |
| It keeps a shortcut going that you no longer need | Every start has its own number, and only the last one is answered. An older one ends at its next step |
| "Newest first, at most 150" says nothing about what was left out | When 150 come, only the time after the oldest of them counts as read. When all of them came within a minute, the app asks for that minute alone |
| A long run makes the phone warm | `rest`: the shortcut waits a few seconds |

### How long it takes

In the simulator on a busy Mac it reads 20 to 50 messages a second. **On a real iPhone this was not measured yet.** The makers of similar apps speak of 15 to 30 minutes for a year (Bubble Wrapped), or 16 minutes for 7,000 messages and 34 for 29,000 (Unbubble). That is why the newest days come first and can be played at once.

## Counting on the phone

The rules are those of `README.md`, "What is counted". The phone knows less than the database on a Mac, and works out the rest:

| | Mac | iPhone |
| --- | --- | --- |
| Which messages are yours | It is in the database | In a chat called Ana with texts from Ana and from one other name, that other name is you. So is the only name in a chat that is called by a number |
| What is a group | It is in the database | Somebody else than the one the chat is called after writes in it |
| Reactions and stickers | It is in the database | The kind of the message says it |
| Second copies by SMS | Left out | Cannot be told apart from a text that was sent twice, so they count |
| Somebody new this year | Yes | No: that would need last year, too |
| Photos, number of people in a group | Yes | No |

These decisions are made for the whole year at once, whenever a story is made: the more has been read, the surer they are.

**Without a card of your own in Contacts** your texts carry no name. In a chat with one person that does no harm. In a group nobody can tell them from the texts of somebody who is not in your contacts, and those then count as yours. The app says so while it reads, and how to change it.

**What is on the disk while it reads:** for every message the time, the sender, the chat, how many words it had, its emoji and its ordinary words in their order, because the phrases card needs them. Private words and words in no dictionary are left out, and so are names, unless they are ordinary words, too (Grace, Mark). That is still as private as the messages themselves. So iOS keeps these files encrypted while the phone is locked, they are in no backup, and they are deleted as soon as the story is made, or when you choose to delete them.

**iOS keeps a copy of its own.** It writes down what a shortcut hands to an app, in a folder that only iOS can read. In a simulator all the messages were still there after the story was ready. The app now asks iOS to delete that after every stretch (`KeepPart.deleteTraces`). **Whether this works has not been checked yet.**

**Same history, same story.** `ios/Tools/make_histories.py` invents nasty little histories (clock changes, two groups with the same name, strangers, odd texts) and lets Python count them. A test in Swift counts them, too, and compares every number. Who you are is worked out before that, by the same rules on both sides, so it has tests of its own with a known answer.

## The hand-off from a Mac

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
| Counting, against the Mac | `ios/WrappedTests/CountingTests.swift`: every number of 38 invented histories |
| Who you are | `ios/WrappedTests/CountingTests.swift`: with and without a card of your own, with people you never saved, with a group called like a friend |
| What to look for next, stops, lists that do not fit together, two runs at once | `ios/WrappedTests/ReadingTests.swift`, with a stand-in for the shortcut |
| Reading the story, the words, the player's clock, saving and deleting | `ios/WrappedTests`. All of these also run without a simulator: `swift test --package-path ios` |
| Taps, swipes, holding, pause, every card in order, all screens before the story | `ios/WrappedUITests` |
| The shortcut fits the app: name, version, steps, answers, signs | `tests/test_ios_app.py` |
| Both sides count alike, know the same word lists and every part of the story | `tests/test_ios_app.py` |
| The Mac's half of the hand-off: wrong numbers, two phones, hanging up, other versions | `tests/test_iphone.py` |
| Both halves together, over Bonjour, up to deleting the story | `ios/Tools/try_handoff.py` |

By hand, in a simulator with iOS 27.3 and a stand-in for Messages: the real shortcut from the first tap to the story, with up to 4,000 messages, with missing texts, in the background, with "Don't Allow" and "Allow Once", and after its process was killed. All numbers were those of the Mac.

All people, numbers and messages in the tests and in the example are invented.

**Not tried yet:** a real iPhone with real messages. A simulator has none, so these can only be seen there:

- how long it takes, and whether it goes on while the phone is locked;
- whether Apple's own list of messages is complete right after an update of iOS;
- what iOS calls a chat with somebody who is not in your contacts. The app expects the number. If it is "Maybe: Zoe" or the name of a company, the chat counts as a group.

## Left out on purpose

- **Reading while nobody asked for it.** A shortcut could run every night. The story is about a year, so once is enough.
- **Last year.** It would double the time for one card.
- **A window on the Mac.** For now the Mac's half is a Terminal command. A Mac app can take it over with one button: it only has to announce `_imsg-wrapped._tcp`, speak the lines above and send the same `S`. The iPhone app would not change.
- **AirDrop as a way to send the story.** It works without a common network, but the file lands in the Files app and has to be opened from there.
- **iCloud.** It needs a paid developer account and puts the story on a server.
- **iPad and landscape.** The cards are made for a tall screen.
