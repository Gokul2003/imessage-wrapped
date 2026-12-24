# Year in Yap, the Mac app

Download, open, click **Dive in**, click **Allow**. Your story plays. No Terminal, no Python to install.

It is the same counting and the same story as `./wrapped`: the Python code of this repository, running inside a small
Swift app. The website, [yearinyap.vercel.app](https://yearinyap.vercel.app) (`web/landing`), hands it out. A website could
never do this itself: it cannot ask for the Messages folder. An app can, with one click.

## What happens to the messages

The app never writes to your messages, and it never connects to the internet. It makes an instant copy of `chat.db` and
`chat.db-wal` in the temporary folder, opens it, deletes it at once and reads on through the open file. The whole step takes
about a millisecond. (For that moment, another program running as the same person could read the copy.) If a copy cannot be
deleted, the app stops and says so. If the app is killed in just that millisecond, the next start deletes the copy.

What stays on the Mac: a picture if you save one, a small settings file and WebKit's empty folders.

**No network.** Nothing in the app needs a connection. Four locks keep it that way:

1. The page's policy allows no connections.
2. WebKit drops every request that is not for a bundled file.
3. A click on a link does nothing (`web/everyframe.js`). For links the first two come too late: WebKit looks up the name and
   connects before it asks the app. The app has no links, and names and messages are shown as plain text.
4. Everything WebKit connects to has to go through a proxy that does not exist (`nowhere` in `Sources/App.swift`). This one
   alone stops every way out we tried, but it needs macOS 14. On macOS 13 only the first three are there, and that was not tried.

**No hidden ways in.** The app has one option, `--can-read`: it answers yes or no to "can this process open the Messages
history?" and ends. It needs that after Full Disk Access was given, takes no path and shows nothing. Anything else that starts
with `--` ends the app at once. The self test, which can write a story to a folder, is only in the build from `./build.sh test`; `build.sh`
refuses to make the file for people if a trace of it is in the real app.

## The permission may last, and how to undo it

- **The Messages folder,** and Attachments inside it if you allowed the group photos. macOS writes the click down on the folder
  itself (an attribute called `com.apple.macl`), so it may still count the next time you open the app. It is not shown in System
  Settings, and Apple does not document how to undo it. Howard Oakley (eclecticlight.co, April 2026) found that restarting the
  Mac is the best and perhaps the only way.
- **Contacts.** System Settings > Privacy & Security > Contacts, switch it off. Or:
  `tccutil reset AddressBook io.github.gokul2003.year-in-yap`
- **Full Disk Access,** if you used it. System Settings > Privacy & Security > Full Disk Access, select the app, click the
  minus button.

## What each outcome means

| You see | It means |
|---|---|
| The story plays after Allow | One click is enough. This is the usual result, but on macOS 27 the question for group photos can come first. |
| The question goes away and a window with files is left | You clicked **See the folder**, or this macOS did not take the click under the card. That window is the real one: click **Allow** there. Or you pressed a key that picks another folder: click **Cancel**. For your messages, start again. For the group photos, the story goes on without them. |
| The story plays without a question | The app could already read the folder: an earlier Allow still holds, or it has Full Disk Access. |
| "Group photos as well?" before the story plays | Some of these groups have a photo of their own, and this macOS keeps those in one more closed folder. **Allow** shows them. After **Cancel** these groups get letters, like groups without a photo. |
| You allowed that, and the groups still have letters | macOS did not accept that click. Full Disk Access would open the folder. Or the photos are in iCloud only. |
| "Your Mac wants it by hand." | macOS did not accept the click for Messages. Click **Open Settings** and follow the steps there; the app notices and goes on by itself. |
| "No texts were read." | The question was cancelled. Click **Dive in** again. |
| "Not that folder." | Another folder was chosen. **Try again** opens the right place. |
| "Nothing in there." | This Mac has no saved messages. |
| "Nobody in there yet." | There are messages, but no conversations with people. |
| "Messages was typing." | The history kept changing while it was read. Quit Messages and try again. |
| "That's a lot of texts." with **Try again** | Most likely the Mac ran out of memory. Closing other apps can help. |
| "That's a lot of texts." with **Start over** or **Quit** | The engine's own 4 GB are full. Not expected: 866,000 messages needed about a fifth of that. |
| "One copy is left." | The instant copy of the messages could not be deleted, so the app stopped. **Show it** shows the copy in Finder. |
| "This needs macOS 13." | Finder says this itself before the app starts. The screen is for whoever gets past that. |
| "Your Mac needs an update." | macOS 13 or later, but its WebKit is too old for the story. |

## What a person has tried, and what is still open

The one click works: on macOS 27.0.1, with a copy signed with a Developer ID and started from Finder, Allow was clicked once
and the story played. (The app had another name and identifier then.)

Everything else is tested automatically, apart from these. They need a person, because they need a real macOS dialog, or
another Mac:

- **The second click, for group photos.** Whether macOS accepts it is not known. If not, the groups keep their letters.
- **The card over the folder window** (`Sources/Card.swift`) was tried on macOS 27.0.1 only. On another version it may sit a little
  off, or macOS may not take the click under it. Then it goes away by itself after a second click. `sh test/card.sh live` tells.
- **macOS 27.3 and later.** Whether the one click still opens Messages there is not known. For other protected folders it does.
  Some say that macOS then asks by itself; we found no proof. If the click is refused, the "by hand" screen comes. Its Full Disk
  Access steps are from Apple's description, and its Open Settings button can only open Privacy & Security, not the exact list,
  because Apple removed that link.
- **The disk image** was opened on macOS 27.0.1 only, marked as a download: no question, and its window looks as it should.
- **macOS 13.0** is the oldest version, and the story needs a WebKit from about 2023. Not tried, we have no older Mac.
- **Intel** is built but was never run: this Mac has no Rosetta.

Start it **from Finder, not from a terminal**. An app started from a terminal borrows the terminal's Full Disk Access, and the
test would prove nothing.

## For developers

Needs Xcode and Python 3.14, the version inside the engine.

```
./build.sh                              the app and the disk image people download, in build/
./disk.sh "build/Year in Yap.app" FILE.dmg             only the disk image, around that app
SIGN="Developer ID Application: NAME (TEAMID)" ./build.sh      the same, signed so that macOS keeps knowing it
./build.sh test                         the same app with the self test in it, in build-test/. Never give it away.
sh test/selftest.sh                     every situation that needs no person, with a 1.3 GB history
sh test/selftest.sh "" quick            the same without that history, about 6 minutes
PART=2/5 sh test/selftest.sh "" quick   only the second of five parts. They can run at the same time: about a minute.
SHOTS=/some/folder sh test/selftest.sh "" quick      also draws every screen, large and small
sh test/card.sh                         the question for the folder, over a real folder window with an invented folder. About
                                        20 seconds. It comes to the front: hands off meanwhile, and not with a locked screen.
sh test/card.sh live                    the same with real clicks and keys, about 50 seconds
NATIVE=../venv/bin/python sh test/selftest.sh        also compares every number with the Terminal version
```

- `Sources/Outside.swift` holds everything that asks a person or touches the Mac: the window, the panels, Contacts, Settings.
  The self test puts an invented Mac in its place, so no dialog ever opens in it.
- **The question for the folder.** macOS opens Messages only for a click in its own folder window, and that looks like Finder.
  `Sources/Card.swift` lays a card with one plain question over it and leaves its real Allow and Cancel free. The app cannot
  press them. The card has to say truly what the click does, and it goes as soon as another folder is chosen under it.
- **The disk image.** `disk.sh` packs the finished app, because a browser cannot download a folder. `Support/disk.swift` draws
  what stands in its window and `Support/disk.py` says where. Apple's approval is attached to the app in it. The image itself is
  only signed, because Xcode sends nothing but apps to Apple. macOS opens it like that; Notion and Alfred do the same. Started from
  the image, the app brings the question "Are you sure?" every time, because macOS cannot write the answer down there.
- `web/` is the app's pages, `Sources/` the Swift shell, `engine/` runs the Python code in the page (Pyodide).
- **The changes.** `engine/app.patch` is what the app changes in the code of this repository: contacts arrive as address
  cards, pictures are made by the page instead of `sips`, and nothing is loaded that the story does not use. `build.sh` puts it
  on a copy. If it no longer fits after a change to the code, `tests/test_mac_app.py` fails: apply it by hand to a copy
  (`patch -p1 < mac/engine/app.patch`), repair what was refused, and write the difference back to the file.
- The self test measures every picture on every card, in the usual and the smallest window. It also tries nine ways to reach
  the network, against a server that counts connections nobody uses: all that can connect arrive without the locks, none with
  them.
- Each build without a Developer ID has a new signature, so macOS may ask again. A Developer ID signature stays the same.

## Releasing

A copy that Apple has not checked ("notarized") does not open on other Macs. So never publish one.

1. Raise `CFBundleVersion` in `Support/Info.plist` (and `CFBundleShortVersionString` when people should notice).
2. `./release.sh` builds it, asks, sends it to Apple, waits for the approval and attaches it. If that takes too long, stop it
   and go on later with `CONTINUE=1 ./release.sh`. Do not build again before that: it deletes what was sent.
3. `gh release create v1.0 build/Year-in-Yap.dmg` with that version. The website always hands out the newest release, under
   `/Year-in-Yap.dmg` (`web/landing/vercel.json`), so the file must keep its name.
4. Download it once with a browser and open it from Finder.
