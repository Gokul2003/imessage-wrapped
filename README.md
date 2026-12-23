# iMessage Wrapped

A year in review of your Messages, in the style of Spotify Wrapped. It reads the message history
on your Mac and makes two HTML pages: a story of full-screen cards to click through, and a long
report with every number behind it. Your top people and group chats, streaks, busiest days,
favorite hours, emoji, phrases, reply times and more, with the photos from your contacts.
There is an [iPhone app](#on-your-iphone), too. It also works without a Mac.

**Private by design.** Everything runs on your Mac. Your messages and contacts are only read,
never changed, and never sent anywhere. The internet is used once, to download the Python
packages and a word list during the first run. The iPhone app counts on the iPhone, or gets the
finished story from your Mac directly, without a server in between.

## Quick start

You need a Mac with macOS 12 or newer and your messages in the Messages app. In Terminal:

```bash
git clone https://github.com/Gokul2003/imessage-wrapped.git
cd imessage-wrapped
./wrapped
```

The first run sets itself up (a minute or two, about 500 MB in this folder), then your story
opens in the browser. If macOS offers to install the "Command Line Developer Tools", accept: they
contain both `git` and Python.

**Using an AI coding agent on your Mac (Codex, Claude Code, ...)?** Give it this repo's link and say
"set this up and open my story". The steps for it are in [AGENTS.md](AGENTS.md). You still have to turn
on Full Disk Access yourself.

## Full Disk Access

macOS protects your messages, so your terminal app needs permission first. `./wrapped` tells you
when it is missing and can open the right page. By hand:

1. Open **System Settings > Privacy & Security > Full Disk Access**.
2. Turn on the switch for the app you type in (Terminal, iTerm, Visual Studio Code, ...). If it is
   not in the list, click **+** and add it. Terminal is in Applications > Utilities.
3. Quit that app completely (Command-Q), open it again, and run `./wrapped` again.

**On macOS 27.3 or newer** step 2 is longer: click **+**, choose the app and click **Add**, then
**Bypass System Protections**. Click **OK** next to each of the three warnings (scroll down for the
third), then **Turn On Full Disk Access**, enter your password and click **Modify Settings**. The
warnings are about everything that app could do; this program only reads your messages and contacts.

You can take the permission away again afterwards.

## On your iPhone

The same story as a native app for iOS 26 or newer, in one of two ways:

**With the iPhone alone.** iOS lets no app read messages, but a shortcut may. So the app comes with one,
which hands your messages to the app on the same phone:

1. Open **Wrapped**, tap **Make my Wrapped**, add the shortcut and go back to the app.
2. iOS asks three times whether the shortcut may. Tap the last button each time.
3. The app counts this year, the newest messages first. After the last 30 days you can already play it.

**With your Mac, in seconds:**

1. On your Mac, run `./wrapped --iphone`.
2. On your iPhone, open **Wrapped**, tap **Got a Mac? That's faster**, and tap **Allow** when it asks about
   your local network. Both devices need to be on the same Wi-Fi.
3. The iPhone shows six digits. Type them on your Mac, and the story plays.

After that the story stays on the phone. The app is not in the App Store: [ios/README.md](ios/README.md)
says how to put it on your phone with Xcode, which needs a Mac once.
[How it works](docs/plans/2026-12-22-iphone-app-design.md) explains the design.

## Options

| Command | Report |
| --- | --- |
| `./wrapped` | This year so far (in January: last year) |
| `./wrapped --year 2024` | One calendar year |
| `./wrapped --all-time` | Your whole history |
| `./wrapped --iphone` | Also sends the story to the [iPhone app](#on-your-iphone) |
| `./wrapped --check` | No report, only checks that everything is ready |
| `./wrapped --no-open` | Makes the pages without opening them |
| `./wrapped --no-photos` | Shows initials instead of contact and group photos |
| `./wrapped --db PATH` | Reads another copy of `chat.db`, for example from a backup |

The story is saved as `output/story_2024.html` (one year) or `output/story.html` (all time), the long
report as `output/wrapped_2024.html` or `output/wrapped.html`. The last card of the story links to the
report, so keep the two files together. Tap or click the right side of a card for the next one and
the left side to go back; the arrow keys and swiping work too.

Photos of people and groups come from Contacts and Messages on this Mac and are stored inside the
pages. Add `--no-photos` if you want to share a page without faces. Names still appear in it.

## What is counted

**A message** is one text, photo, video, voice message or other attachment that you sent or
received. These are not counted: tapbacks and reactions, stickers placed on a message, notices
such as "Ana named the conversation", unsent messages, messages that could not be sent, scheduled
messages that have not gone out yet, and second copies.

- A second copy is the same text from the same person on another service: an iMessage that did not
  arrive and was sent again by RCS or SMS within an hour, or two copies within two minutes.
- Reactions from Android phones arrive as ordinary texts. They are recognized in English
  (`Liked “...”`) and as an emoji (`👍 to “...”`), not in other languages.
- Sent messages whose text is missing from the database count as messages without words.

**Individual chats** are conversations with one other person. Someone who is not in your contacts
is included when you really talked (at least 3 messages each way) and is shown as "Unsaved" with
the last 4 digits. Chats where nearly everything goes one way, unsaved short codes, businesses and
notes to yourself are left out.

**Group chats** are conversations with two or more other people. A group is included when you ever
wrote in it or when at least one member is in your contacts. A group without a name is shown by its
most active members. iMessage, SMS and RCS copies of a group are one group when the people and the
name are the same; an SMS or RCS copy may lack the name.

| Number | Individual | Group |
| --- | :---: | :---: |
| Total, sent, received, per day, busiest day, hours, weekdays, words, emoji, phrases | yes | yes |
| Top people, streaks, balance, reply times, other facts about a person | yes | |
| Top groups, most active person across your groups | | yes |

So the big total is always individual plus group messages, and a person's number is what the two
of you wrote to each other directly. Times are in your Mac's time zone.

**The iPhone app on its own** counts by the same rules, but iOS tells it less than the Mac's database. It
covers this year (in January the last one). Who you are and which chats are groups it works out from the
names, second copies count as messages, and there are no photos and no card about somebody new. A group
in which only one other person wrote may count as a chat with that person if it has their name. If you have
no card of your own in Contacts, texts in groups from people whom you have not saved count as yours.

## Your data

- `output/` holds the reports and, in `output/data/`, a readable copy of your messages for the
  statistics. Git ignores it, and other accounts on your Mac cannot open it. Look through a report
  before you share it: it contains names.
- iCloud uploads what is in a synced Desktop or Documents folder. Keep this folder somewhere else,
  such as your home folder, if you do not want a copy of the reports there.
- To start over or remove everything, delete `output/` and `venv/`, or the whole folder.

## Names and exclusions

Names come from your Mac's contacts. To change them, create `contacts_overrides.json` in this folder
(Git ignores it too):

```json
{ "Jane Old-Name": "Jane Doe", "+1 555 555 0123": "Jane Doe", "jane@example.com": "Jane Doe" }
```

A name on the left renames that person everywhere. A number or email on the left names only that
number or email, which is how you merge two numbers of one person, or separate two people who have
the same name.

To leave people or groups out, add their names to `EXCLUDED_CONTACTS` in `config.py`.

## If something goes wrong

Start with `./wrapped --check`. It says what is ready and what is not.

- **"Operation not permitted", or it keeps asking for Full Disk Access:** the switch must be on for
  the app you type in, and that app must be quit completely and reopened afterwards.
- **Fewer messages than on your iPhone:** the Mac only knows what it has synced. Turn on Messages in
  iCloud on both, open Messages on the Mac and give it time. If the story starts later than you
  expect, check **Messages > Settings > General > Keep messages** too. Deleted messages, and those removed by
  a "Keep Messages" limit, are gone.
- **The iPhone does not find the Mac:** both need the same Wi-Fi, a VPN has to be off on both, and
  Wrapped needs **Settings > Apps > Wrapped > Local Network** on the iPhone. Some guest and campus
  networks keep devices apart. Use another Wi-Fi there, or try the Personal Hotspot of the iPhone.
- **Names are missing:** open the Contacts app and check that the people are there.
- **"Permission denied" when starting:** run `bash wrapped` instead of `./wrapped`.
- **No suitable Python:** version 3.9 or newer is needed. `./wrapped` lists ways to get it. To use
  a specific one: `WRAPPED_PYTHON=/path/to/python3 ./wrapped`.
- **The setup stopped halfway:** run `./wrapped` again; it repairs itself. As a last resort, delete
  the `venv` folder first.

## For developers

```bash
python3 -m venv venv
venv/bin/python -m pip install -r requirements-dev.txt
venv/bin/python -m pytest
```

The tests use an invented Mac with invented people, never your data. To see a report from it,
run `venv/bin/python tests/fakemac.py /tmp/fakemac` and then the command it prints.
`venv/bin/python main.py` takes the same options as `./wrapped`, except that it covers all time unless you
pass `--year`, and opens the report only with `--open`. The iPhone app and its tests are in
[ios/](ios/README.md).

## Credits

Based on [jaswsunny/imessage-wrapped](https://github.com/jaswsunny/imessage-wrapped), the original
project. Its README states the MIT license; it does not include a license file.
Not affiliated with Apple or Spotify.
