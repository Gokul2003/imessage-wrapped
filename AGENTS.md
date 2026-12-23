# Instructions for AI agents

Goal: make this person's iMessage Wrapped story on their own Mac and open it in their browser.
This needs a shell on their Mac. In a chat without one, walk the person through the README instead.

1. Check that this is a Mac (`uname` prints `Darwin`) and that you are in this folder. If not, clone
   https://github.com/Gokul2003/imessage-wrapped.git first.
2. Run `./wrapped` outside any sandbox. It reads `~/Library/Messages` and the address book, and downloads
   Python packages on the first run, so ask for the approval you need. Allow about 5 minutes.
   Options: `--year 2025`, `--all-time`, `--no-photos` (initials instead of faces), `--check`.
3. If it reports missing Full Disk Access, stop and ask the person to do this themselves: System Settings >
   Privacy & Security > Full Disk Access, turn on the app you are running in (the message names it, and lists
   the extra steps of macOS 27.3 and newer), quit that
   app completely and reopen it. Then run `./wrapped` again. Never try to work around this permission.
4. The story opens in the default browser. To open it again, or in Chrome:
   `open -a "Google Chrome" output/story_<year>.html` (`output/story.html` for all time).
5. If the person wants the story on their iPhone: the app is in `ios/` and is installed with Xcode, see
   ios/README.md. It can count on the phone itself with a shortcut. `make_shortcut.py --sign` makes that one with
   the Apple Account of this Mac, so ask first. Or `./wrapped --iphone` sends the story over. It asks for a
   number that the phone shows. You cannot see it, so ask the person to run it in their own terminal window.
6. If something else fails, run `./wrapped --check` and follow what it says.

Privacy: `output/` and the Messages database hold private conversations, including other people's. Do not
read, print, summarize, upload or commit them. You do not need to look inside to finish this: the exit code and
the printed paths are enough. The database is only ever read, never changed.

Working on the code? See CLAUDE.md and "For developers" in README.md.
