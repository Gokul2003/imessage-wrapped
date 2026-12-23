# Wrapped for iPhone

Your story from `./wrapped` as an iPhone app: 17 full-screen cards, drawn natively. The Mac counts, the phone plays.
[Why it works this way](../docs/plans/2026-12-22-iphone-app-design.md)

You need a Mac with Xcode 27, and an iPhone with iOS 26 or newer. (Xcode 26 may work too. It has not been tried.)

## Try it without a phone

1. Open `ios/Wrapped.xcodeproj` in Xcode.
2. Choose an iPhone simulator at the top and press Run (Command-R).
3. Tap **See an example first**, or **Get my Wrapped** and run `./wrapped --iphone` in Terminal. The simulator finds the Mac too.

## Put it on your iPhone

1. In Xcode, open **Settings > Accounts** and add your Apple Account. A free one is enough.
2. Click **Wrapped** at the top of the file list, then the target **Wrapped**, then **Signing & Capabilities**, and choose your team.
3. Connect the iPhone with a cable, tap **Trust**, and choose it at the top of the Xcode window.
4. On the iPhone, turn on **Settings > Privacy & Security > Developer Mode**. The switch only appears after the first connection, and the
   phone restarts.
5. Press Run. If the phone says the developer is not trusted, allow it under **Settings > General > VPN & Device Management**.

With a free account the app stops opening after 7 days. Press Run again: the story stays on the phone.

## Get your story

1. On the Mac: `./wrapped --iphone`, or with `--year 2025` or `--all-time`.
2. On the iPhone: **Get my Wrapped**, then **Allow**.
3. Type the six digits from the iPhone on the Mac.

**It keeps looking for the Mac?** Both need the same Wi-Fi, a VPN has to be off on both, and **Settings > Apps > Wrapped > Local Network**
has to be on. If macOS asks whether Python may accept incoming connections, allow it.

## Work on it

| Folder | What is in it |
| --- | --- |
| `Wrapped/Model` | The story as the Mac sends it |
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

To open a certain screen, for a picture or while working on it, start the app with arguments such as `-screen example -card clock -still YES`
or `-screen connect -step number`. All of them are in `Wrapped/App/Launch.swift`.

The people and numbers in `Example.json` are invented. `Tools/make_example.py` makes the file again from the invented Mac of the tests.
