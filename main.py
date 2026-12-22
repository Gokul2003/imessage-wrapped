"""Make the iMessage Wrapped report. `python main.py --help` lists the options."""
import sys

if sys.version_info < (3, 9):
    sys.exit("iMessage Wrapped needs Python 3.9 or newer; this is %d.%d." % sys.version_info[:2])

import argparse
import importlib
import os
import pickle
import platform
import shutil
import sqlite3
import subprocess
from pathlib import Path

import config
from config import WrappedError
from database import connect_db

# pip name -> module. The other modules of this project need these, so they are imported late.
PACKAGES = {'numpy': 'numpy', 'pandas': 'pandas', 'pyarrow': 'pyarrow', 'scikit-learn': 'sklearn',
            'plotly': 'plotly', 'nltk': 'nltk', 'emoji': 'emoji'}


# ---------------------------------------------------------------- what the report needs

def _machine_problem():
    if sys.platform != 'darwin' and config.CHAT_DB_PATH == config.DEFAULT_CHAT_DB_PATH:
        return ("iMessage Wrapped needs a Mac, because only macOS keeps the Messages history. "
                "To read a copy of chat.db here, pass --db PATH.")


def _package_problem():
    broken = []
    for name, module in PACKAGES.items():
        try:
            importlib.import_module(module)
        except Exception:  # not installed, or built for another Mac or Python
            broken.append(name)
    if broken:
        return (f"Python packages are missing or do not work here: {', '.join(broken)}. Install them with: "
                f"{sys.executable} -m pip install -r {Path(__file__).resolve().parent / 'requirements.txt'}")


def _output_problem():
    try:
        config.make_output_dirs()
    except OSError as e:
        return f"The output folder {config.OUTPUT_DIR} cannot be created ({e.strerror}). Set WRAPPED_OUTPUT_DIR."
    if not os.access(config.DATA_DIR, os.W_OK):
        return f"The output folder {config.OUTPUT_DIR} cannot be written to. Set WRAPPED_OUTPUT_DIR."


# ---------------------------------------------------------------- the report

def load_messages():
    """Read, name and filter the messages.

    Returns (df, drop_log): the counted messages of every year, direct and group (see
    extract.extract_messages and contacts.name_conversations for the columns), and
    [message_id, year, reason, is_group] of every row that does not count.
    """
    import pandas as pd
    from contacts import (create_contact_mappings, load_contact_overrides, load_contacts, name_conversations,
                          prompt_for_unresolved, save_contact_mappings, warn_shared_names)
    from extract import extract_messages, get_groups, get_own_handles_from_db

    print("\n[1/6] Extracting messages...")
    book = load_contacts()
    own_handles = get_own_handles_from_db() | book.own_handles
    df, dropped = extract_messages(exclude_handles=own_handles, return_dropped=True)

    print("\n[2/6] Finding out who is who...")
    print(_describe_contacts(book))
    if len(df):
        groups = get_groups(exclude_handles=own_handles)
        handles = set(df['contact_id'].dropna()) | {h for g in groups.values() for h in g.members}
        mappings = create_contact_mappings(sorted(handles), book.names, load_contact_overrides())
        save_contact_mappings(mappings)
        df, not_counted = name_conversations(df, groups, mappings, book.first_names)
        dropped = pd.concat([dropped, not_counted], ignore_index=True)
    if df.empty:
        raise WrappedError("There are messages here, but no conversations with people yet, only things like "
                           "one-way notifications, codes and reactions. Text somebody and try again.")

    counts = dropped.groupby(['reason', 'is_group']).size().unstack(fill_value=0).reindex(columns=[False, True], fill_value=0)
    print("Left out, all years (direct / group): " + ', '.join(
        f"{reason} {n[False]:,} / {n[True]:,}" for reason, n in counts.iterrows()))
    direct = df[~df['is_group']]
    print(f"Counted, all years: {len(df):,} messages = {len(direct):,} with {direct['contact_name'].nunique():,} people "
          f"+ {len(df) - len(direct):,} in {df.loc[df['is_group'], 'chat_key'].nunique():,} groups")
    unnamed = prompt_for_unresolved(df, mappings, top_n=10)
    if unnamed:
        print("Biggest chats with people who are not in Contacts (name them in contacts_overrides.json):")
        for handle, n in unnamed:
            print(f"  {handle}: {n:,} messages")
    warn_shared_names(df, book, mappings)
    return df, dropped


def _describe_contacts(book):
    if book.names:
        return f"Names from {book.source}: {len(set(book.names.values())):,} people"
    why = ("Your address book is empty" if book.source else
           "Your address book could not be read (Full Disk Access allows it)")
    return f'{why}, so people show up as "Unsaved ·1234", the last digits of their number.'


def main(year=None):
    """Make the story and the long report for one year, or for everything.

    Returns the path of the page to open: the story, or the report if the story could not be made.
    Raises WrappedError.
    """
    print("=" * 60)
    print("iMessage Wrapped Generator")
    print("=" * 60)
    for problem in (_machine_problem(), _package_problem(), _output_problem()):
        if problem:
            raise WrappedError(problem)
    from analysis.report_inputs import build_report_inputs
    from report import generate_report, save_report

    df_all, drop_log = load_messages()
    report_kwargs = build_report_inputs(df_all, drop_log, year)

    # Test hook: dump the report inputs so the UI can be iterated on without rerunning analysis
    if os.environ.get("WRAPPED_DUMP_INPUTS"):
        with open(os.environ["WRAPPED_DUMP_INPUTS"], "wb") as f:
            pickle.dump(report_kwargs, f)

    print("\n[6/6] Writing the report...")
    html = generate_report(**report_kwargs)
    output_path = save_report(html, filename="wrapped.html" if year is None else f"wrapped_{year}.html")

    story_path = _make_story(report_kwargs, df_all, output_path.name, year)

    print("\n" + "=" * 60)
    print("Done!")
    print(f"Data saved to: {config.DATA_DIR}")
    if story_path:
        print("\nOpen your story with:")
        print(f"  open '{story_path}'")
    print("\nOpen the long report with:")
    print(f"  open '{output_path}'")
    print("=" * 60)
    return story_path or output_path


def _make_story(report_kwargs, df_all, report_name, year):
    """Write the click-through story. A problem here must not cost anyone their report."""
    from analysis.report_inputs import build_story_inputs
    from story import generate_story, save_story
    try:
        kwargs, df, df_all = build_story_inputs(report_kwargs, df_all)
        if df.empty:
            print("No story this time: it needs one-on-one chats, and there are only group chats here.")
            return None
        html = generate_story(kwargs, df=df, df_all=df_all, report_href=report_name)
        return save_story(html, "story.html" if year is None else f"story_{year}.html")
    except Exception as e:
        print(f"The story could not be made ({type(e).__name__}: {e}). The long report is fine.", file=sys.stderr)
        return None


# ---------------------------------------------------------------- command line

def doctor():
    """Print what is ready and what is not. Returns True when the report can be made."""
    ready = True

    def line(label, problem, detail):
        nonlocal ready
        ready = ready and not problem
        print(f"[{'NO' if problem else 'ok'}] {label}: {problem or detail}")

    print("iMessage Wrapped check\n")
    line("Computer", _machine_problem(), f"macOS {platform.mac_ver()[0]}, {platform.machine()}"
         if sys.platform == 'darwin' else platform.system())
    line("Python", None, f"{platform.python_version()} ({sys.executable})")
    package_problem = _package_problem()
    line("Python packages", package_problem, "all installed")

    try:
        conn = connect_db()
        rows = conn.execute("SELECT COUNT(*) FROM message").fetchone()[0]
        conn.close()
        line("Full Disk Access", None, f"{config.CHAT_DB_PATH} can be read")
        line("Messages", None if rows else "The database is empty. Open the Messages app and let it load your "
             "conversations.", f"{rows:,} rows")
    except WrappedError as e:
        line("Messages", str(e), None)

    if not package_problem:
        from contacts import load_contacts
        line("Contacts", None, _describe_contacts(load_contacts()))
    line("Time zone", None, config.TIMEZONE)
    line("Output folder", _output_problem(), config.OUTPUT_DIR)
    print("\nEverything is ready." if ready else "\nNot ready yet. Fix the lines marked [NO], then run this again.")
    return ready


def cli(argv=None):
    """Run from the command line. Returns the exit code."""
    parser = argparse.ArgumentParser(description="Make a private year-in-review report from your Messages history.")
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--year", type=int, help="only this year (writes wrapped_<year>.html)")
    period.add_argument("--all-time", action="store_true", help="your whole history (the default)")
    parser.add_argument("--db", metavar="PATH", help="read this copy of chat.db")
    parser.add_argument("--open", action="store_true", help="open the report when it is done")
    parser.add_argument("--check", action="store_true", help="only check that everything is ready")
    args = parser.parse_args(argv)
    if args.db:
        config.CHAT_DB_PATH = Path(args.db).expanduser()
    try:
        if args.check:
            return 0 if doctor() else 1
        path = main(args.year)
    except WrappedError as e:
        problem = str(e)
    except sqlite3.Error as e:
        problem = f"The Messages database could not be read ({e}). Quit the Messages app and try again."
    except KeyboardInterrupt:
        problem = "Stopped."
    else:
        if args.open and shutil.which("open"):
            subprocess.run(["open", str(path)], check=False)
        return 0
    print(f"\n{problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(cli())
