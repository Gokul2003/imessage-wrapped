# iMessage Wrapped

A year in review of your Messages, in the style of Spotify Wrapped. It reads the message history
on your Mac and makes a click-through story: your number one, top five, streaks, busiest day,
favorite hours, emoji, phrases, reply times and more. A longer report with charts comes with it.

**Private by design.** Everything runs on your Mac. Your messages and contacts are only read,
never changed, and never sent anywhere. The internet is used once, to download the Python
packages and a word list during the first run.

## Quick start

You need a Mac with macOS 12 or newer and your messages in the Messages app. In Terminal:

```bash
git clone https://github.com/Gokul2003/imessage-wrapped.git
cd imessage-wrapped
./wrapped
```

The first run sets itself up (a minute or two, about 500 MB in this folder), then your story
opens in the browser. Tap or click right for next and left for back. If macOS offers to install the "Command Line Developer Tools", accept: they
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

You can turn the switch off again afterwards.

## Options

| Command | Report |
| --- | --- |
| `./wrapped` | This year so far (in January: last year) |
| `./wrapped --year 2024` | One calendar year |
| `./wrapped --all-time` | Your whole history |
| `./wrapped --check` | No report, only checks that everything is ready |
| `./wrapped --no-open` | Makes the report without opening it |
| `./wrapped --db PATH` | Reads another copy of `chat.db`, for example from a backup |

Stories are saved as `output/story_2024.html` (one year) or `output/story.html` (all time), and the long
reports beside them as `wrapped_2024.html` and `wrapped.html`.

## What is counted

**A message** is one text, photo, video, voice message or other attachment that you sent or
received. These are not counted: tapbacks and reactions, stickers placed on a message, notices
such as "Ana named the conversation", scheduled messages that have not gone out yet, and second
copies of the same message.

**Individual chats** are conversations with one other person. Someone who is not in your contacts
is included when you really talked (at least 3 messages each way) and is shown as "Unsaved" with
the last 4 digits. Chats where nearly everything goes one way, short codes, businesses and notes to
yourself are left out.

**Group chats** are conversations with two or more other people. A group is included when you ever
wrote in it or when at least one member is in your contacts. A group without a name is shown by its
most active members.

| Number | Individual | Group |
| --- | :---: | :---: |
| Total, sent, received, per day, busiest day, hours, weekdays, words, emoji, phrases | yes | yes |
| Top people, streaks, balance, reply times, mood, other facts about a person | yes | |
| Top groups, most active person across your groups | | yes |

In the long report the big total is individual plus group messages. The story covers your individual
chats and shows the group total next to them. A person's number is what the two of you wrote to each
other directly. Times are in your Mac's time zone.

## Your data

- `output/` holds the reports and, in `output/data/`, a readable copy of your messages for the
  statistics. Git ignores it. Look through a report before you share it: it contains names.
- To start over or remove everything, delete `output/` and `venv/`, or the whole folder.

## Names and exclusions

Names come from your Mac's contacts. To correct a name, or to merge two numbers of one person,
create `contacts_overrides.json` in this folder (Git ignores it too):

```json
{ "+1 555 555 0123": "Jane Doe", "jane@example.com": "Jane Doe" }
```

To leave people or groups out, add their names to `EXCLUDED_CONTACTS` in `config.py`.

## If something goes wrong

Start with `./wrapped --check`. It says what is ready and what is not.

- **"Operation not permitted", or it keeps asking for Full Disk Access:** the switch must be on for
  the app you type in, and that app must be quit completely and reopened afterwards.
- **Fewer messages than on your iPhone:** the Mac only knows what it has synced. Turn on Messages in
  iCloud on both, open Messages on the Mac and give it time. Deleted messages, and those removed by
  a "Keep Messages" limit, are gone.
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
`python main.py` takes the same options as `./wrapped`, except that it covers all time unless you
pass `--year`, and opens the report only with `--open`.

## Credits

Based on [jaswsunny/imessage-wrapped](https://github.com/jaswsunny/imessage-wrapped), the original
project. Its README states the MIT license; it does not include a license file.
Not affiliated with Apple or Spotify.
