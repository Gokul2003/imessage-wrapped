# CLAUDE.md - Project Instructions for AI Assistants

## CRITICAL: Personal Data Protection

### General Rule: NEVER commit personal data to git

Personal data includes:
- **Contact information**: names, phone numbers, emails, addresses
- **Message content**: texts, DMs, emails, chat logs
- **Usage data**: who someone talks to, when, how often
- **Personal identifiers**: usernames tied to real identity, account IDs
- **Sensitive content**: health, finances, relationships, location history
- **Generated reports/analysis** containing any of the above

### Before ANY git operation (add, commit, push):
1. Run `git status` and review EVERY file being staged
2. Ask: "Could this file contain personal data about the user or anyone else?"
3. If yes or uncertain: **DO NOT add it** - ask the user first
4. Check `.gitignore` covers sensitive file patterns
5. When in doubt: "This file may contain personal data. Should I exclude it?"

### The "safekeeping" trap:
- "Save for safekeeping" does NOT mean commit to a public repo
- Personal data belongs in local storage, not version control
- Git history is permanent - force-push doesn't fully delete
- If user wants to preserve something personal, suggest local backup, NOT git

### Red flags - always ask before committing:
- Files with user's name in filename (e.g., `wrapped_<name>.html`, `*_personal*`)
- Output/generated files from data processing scripts
- JSON/CSV files that might contain contact lists or logs
- HTML reports generated from personal data
- Screenshots that might show private content
- Any file in `output/`, `data/`, `results/`, `exports/` directories
- Config files with API keys, tokens, or credentials

---

## Project-Specific: iMessage Wrapped

This project processes **personal iMessage data**. ALL output is sensitive.

### NEVER commit:
- `output/` directory or anything in it (reports, `messages.parquet`, `contacts.json`, stats)
- `wrapped*.html` reports, wherever they are saved
- `*_personal*` files
- `contacts_overrides.json` (real names and numbers)
- `*.shortcut` files (signed with somebody's Apple Account)
- Copies of `chat.db` or of the address book
- Names added to `EXCLUDED_CONTACTS` in `config.py`
- `ios/Config/Local.xcconfig` (the developer's Apple team) and stories used to try the app

### Safe to commit:
- Source code (`.py` files and `wrapped`, without hardcoded personal data)
- Tests: every person, number and message in them is invented (`tests/fakemac.py`)
- The iPhone app in `ios/`. Its `Example.json` is made from the invented Mac (`ios/Tools/make_example.py`)
- `CLAUDE.md`, `README.md`, `requirements*.txt`, `.github/`
- Screenshots made from the invented Mac, never from a real history
- `.gitignore`

### Pre-commit checklist for this project:
```
[ ] No files in output/ being committed
[ ] No *_personal* files and no contacts_overrides.json
[ ] No contacts.json with real names/numbers
[ ] No HTML reports with real message data
[ ] No phone numbers or contact names in code
[ ] Checked git diff for any personal data in changes
```

### Working on the code
- `./wrapped` is the way in for users: it creates `venv/`, installs `requirements.txt` (plus the optional
  `requirements-contacts.txt`) and runs `main.py`. It must keep working with the bash 3.2 of macOS.
- Python 3.9 to 3.14, pandas 2 and 3, Intel and Apple Silicon. Packages need ready-made wheels for all of them.
- `chat.db` and the address book are only ever opened read-only. Nothing is sent over the network, with one exception
  that the user asks for: `./wrapped --iphone` gives the finished story, never the messages, to the app on their own
  phone (`iphone.py`). How and why: `docs/plans/2026-12-22-iphone-app-design.md`.
- Tests: `venv/bin/python -m pip install -r requirements-dev.txt`, then `venv/bin/python -m pytest`.
  `tests/smoke.sh FOLDER` runs the launcher for real on an invented Mac. Do not test on a real history.
- The iPhone app gets its numbers from `story/data.py`, or counts them itself by the same rules in `ios/Wrapped/Counting/`.
  When a card or a key changes, change `ios/Wrapped/Model/Story.swift` and the card in `ios/Wrapped/Cards/` too, and make
  `Example.json` again. When a number is counted in another way, change both sides and run `ios/Tools/make_histories.py`.
  `tests/test_ios_app.py` fails when the Python side has changed, `swift test --package-path ios` when the Swift side has. Run both.
- The shortcut of the app is on other people's phones. Its name and its steps (`ios/Wrapped/Reading/Steps.swift`) never change.
  `make_shortcut.py --sign` uses the Apple Account of the Mac it runs on: only run it when the user asks for it.
- What counts as a message, and which numbers include group chats, is described in `README.md` under
  "What is counted". Change both together.

---

## When User Asks to Commit

Always verify: "I'll commit [specific files]. This excludes personal data. Correct?"
