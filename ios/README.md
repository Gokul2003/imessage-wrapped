# Wrapped for iPhone

Your year in texts as an iPhone app: 17 full-screen cards, drawn natively. The iPhone counts your messages itself, with the help of one
shortcut. With a Mac it is faster: `./wrapped --iphone` counts there and sends the story over.
[Why it works this way](../docs/plans/2026-12-22-iphone-app-design.md)

Using the app needs an iPhone with iOS 26 or newer. Building it needs a Mac with Xcode 27. (Xcode 26 may work too. It has not been tried.)

## Try it without a phone

1. Open `ios/Wrapped.xcodeproj` in Xcode.
2. Choose an iPhone simulator at the top and press Run (Command-R).
3. Tap **See an example first**. Or tap **Got a Mac? That's faster** and run `./wrapped --iphone` in Terminal: the simulator finds the Mac
   too. **Make my Wrapped** needs a real iPhone, because a simulator has no messages.

## Put it on your iPhone

1. In Xcode, open **Settings > Accounts** and add your Apple Account. A free one is enough.
2. Click **Wrapped** at the top of the file list, then the target **Wrapped**, then **Signing & Capabilities**, and choose your team.
3. Make the shortcut, see below. Without it the app can only show the example and take a story from a Mac.
4. Connect the iPhone with a cable, tap **Trust**, and choose it at the top of the Xcode window.
5. On the iPhone, turn on **Settings > Privacy & Security > Developer Mode**. The switch only appears after the first connection, and the
   phone restarts.
6. Press Run. If the phone says the developer is not trusted, allow it under **Settings > General > VPN & Device Management**.

With a free account the app stops opening after 7 days. Press Run again: the story stays on the phone.

### Make the shortcut

iOS lets no app read messages, but a shortcut may. The app brings one along. It is made for the team you have chosen in Xcode, because iOS
finds the app by its team:

```bash
python3 ios/Tools/make_shortcut.py --sign
```

This puts `Count my texts.shortcut` into `ios/Wrapped/Resources`, and the next build takes it along. An iPhone only accepts a shortcut that
Apple has signed. So this command sends the shortcut to Apple, with the Apple Account of your Mac. There is nothing of yours in it but the id
of your team. Git ignores the file: it is for your own builds.

For an app that you give to others, use a link: it saves them a tap. Open the file, then in the Shortcuts app choose **Share > Copy iCloud
Link**, and put the link into `Shortcut.link` in `Wrapped/Reading/Shortcut.swift`. Everybody who has the link can see the shortcut. Its name must
stay the same for good, and so must the steps in `Steps.swift`: they are on other people's phones.

## Get your story

On the iPhone alone:

1. **Make my Wrapped**, then **Open it**. Choose **Shortcuts**, tap **Add Shortcut**, and go back to Wrapped.
2. It starts by itself. Tap **Allow** once and **Always Allow** twice.
3. Leave it open if you can. It goes on in the background, too, and tells you when it is ready if you want that.

Your texts carry your name only if you have a card of your own: **Settings > Apps > Contacts > My Info**. Without one, texts in groups from people
whom you have not saved count as yours.

With a Mac:

1. On the Mac: `./wrapped --iphone`, or with `--year 2025` or `--all-time`.
2. On the iPhone: **Got a Mac? That's faster**, then **Allow**.
3. Type the six digits from the iPhone on the Mac.

**It stops again and again?** Tap **Go on**: nothing is lost. If iOS keeps asking, tap **Always Allow** and not **Allow Once**.

**It says that it did not start?** The name of the shortcut has to be exactly "Count my texts". If you have added it twice, delete both in the
Shortcuts app and add it again.

**It keeps looking for the Mac?** Both need the same Wi-Fi, a VPN has to be off on both, and **Settings > Apps > Wrapped > Local Network**
has to be on. If macOS asks whether Python may accept incoming connections, allow it.

## Work on it

| Folder | What is in it |
| --- | --- |
| `Wrapped/Reading` | Reads the messages with the shortcut: what to look for next, what came back, the screens |
| `Wrapped/Counting` | Whose message, which chats count, and every number of the story |
| `Wrapped/Model` | What a story is |
| `Wrapped/Cards` | One file per card |
| `Wrapped/Player` | Moves through the cards: time, touch, the bars at the top |
| `Wrapped/Connect` | Finds the Mac and brings the story over |
| `Wrapped/Design` | Colors, type, bubbles, motion |
| `Wrapped/App` | Which screen shows, and the saved story |

Choosing a team in Xcode changes the project file. If you want to commit your work, undo that and put the line
`DEVELOPMENT_TEAM = ABCDE12345` into `ios/Config/Local.xcconfig` instead, which Git ignores.

Every card is a function of the story, its space and the seconds since it appeared. So a card can be drawn on the Mac in seconds:

```bash
ios/Tools/render_cards.sh --to /tmp/cards --phones pro,se,max,duo       # every card, on four sizes of phone
ios/Tools/render_cards.sh --to /tmp/cards --cards clock --times 0.2,0.6,1.2
```

Tests. The first line needs no simulator and takes a few seconds, the others need the name of one you have:

```bash
swift test --package-path ios
xcodebuild test -project ios/Wrapped.xcodeproj -scheme Wrapped -destination 'platform=iOS Simulator,name=iPhone 17e'
python3 ios/Tools/try_handoff.py --simulator 'iPhone 17e'      # the real hand-off, from this Mac to the simulator
```

To open a certain screen, for a picture or while working on it, start the app with arguments such as `-screen example -card clock -still YES`,
`-screen connect -step number` or `-screen reading -step early`. All of them are in `Wrapped/App/Launch.swift`.

All of the people and numbers in this folder are invented, and these files are made by scripts in `Tools`:

| File | Made by | When |
| --- | --- | --- |
| `Resources/Example.json` | `make_example.py` | A card or a key of the story changes |
| `Resources/Words.deflate` | `make_words.py` | The word lists of `story/data.py` change |
| `WrappedTests/Histories.deflate` | `make_histories.py` | The Mac counts something in another way. Then change `Wrapped/Counting`, too |
| `Resources/Count my texts.shortcut` | `make_shortcut.py` | For your own build, see above |

`tests/test_ios_app.py` says so when one of the first three does not fit any more.
