"""The ./wrapped launcher, run for real in bash with a stand-in for Python.

The stand-in only records what it is asked to do, so nothing is downloaded and each test takes a moment.
The full path (real Python, real packages, fake database) is the smoke test in .github/workflows/tests.yml.
"""
import datetime as dt
import os
import pty
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="the launcher is for macOS")

FAKE_PYTHON = r'''#!/bin/bash
note() { printf '%s\n' "$*" >> "$FAKE_LOG"; }
last=${!#}
case "$*" in
  *"-m venv"*) note venv; mkdir -p "$last/bin"; cp "$0" "$last/bin/python" ;;
  *"-m pip --version"*) echo "pip 1" ;;
  *"--upgrade pip"*) ;;
  *"-m pip install"*)
    note "pip $(basename "$last")"
    echo "Collecting numpy<3,>=1.22 (from -r requirements.txt)"
    sleep "${FAKE_PIP_SECONDS:-0}"
    case " ${FAKE_PIP_FAILS:-} " in *" $(basename "$last") "*) echo "ERROR: ${FAKE_PIP_ERROR:-no wheel}"; exit 1 ;; esac ;;
  *"nltk.download"*) note nltk; exit "${FAKE_NLTK_STATUS:-0}" ;;
  *ensurepip*) echo "${FAKE_VERSION:-3.12}" ;;
  *platform.machine*) echo "3.12 ${FAKE_MACHINE:-arm64}" ;;
  *"import array"*) [ ! -e "$(dirname "$0")/damaged" ] ;;
  *main.py*)
    shift
    note "main $*"
    if [ "$last" = --check ]; then
      echo "DOCTOR REPORT"
      exit "${FAKE_CHECK_STATUS:-0}"
    fi
    [ ! -e "$(dirname "$0")/damaged" ] || exit 1
    echo "PYTHONPATH=${PYTHONPATH:-unset}"
    exit "${FAKE_RUN_STATUS:-0}" ;;
esac
'''


class Mac:
    """A fresh copy of the launcher, in a folder with spaces, with its own home."""

    def __init__(self, tmp):
        self.home = tmp / "home"
        self.repo = tmp / "My Stuff & more" / "imessage wrapped"
        self.elsewhere = tmp / "elsewhere"
        self.db = self.home / "Library" / "Messages" / "chat.db"
        self.log = tmp / "calls.log"
        for folder in (self.repo, self.elsewhere, self.db.parent, tmp / "bin"):
            folder.mkdir(parents=True)
        for name in ("wrapped", "requirements.txt", "requirements-contacts.txt"):
            shutil.copy(REPO / name, self.repo / name)
        self.db.write_bytes(b"SQLite format 3\0")
        self.python = tmp / "bin" / "fake-python"
        self.python.write_text(FAKE_PYTHON)
        self.python.chmod(0o755)
        opener = tmp / "bin" / "open"
        opener.write_text('#!/bin/bash\necho "OPENED $*"\n')
        opener.chmod(0o755)
        self.env = {
            "PATH": f"{tmp / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(self.home), "TERM": "xterm",
            "WRAPPED_PYTHON": str(self.python), "FAKE_LOG": str(self.log), "WRAPPED_NOW": "2024-06-15T12:00:00",
        }

    @property
    def venv(self):
        return self.repo / "venv"

    def command(self, *args, script=None):
        return ["/bin/bash", str(script or self.repo / "wrapped"), *args]

    def run(self, *args, script=None, **env):
        return subprocess.run(self.command(*args, script=script), env={**self.env, **env}, cwd=self.elsewhere,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def calls(self):
        """What the stand-in was asked to do since the last look."""
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return lines

    def main_args(self):
        """Arguments of the real run (not of the check before it)."""
        runs = [c for c in self.calls() if c.startswith("main ") and not c.endswith("--check")]
        assert len(runs) == 1, runs
        return runs[0].split(" ", 1)[1].split()


@pytest.fixture
def mac(tmp_path):
    return Mac(tmp_path)


def assert_plain_failure(result, *words):
    text = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Traceback" not in text and "line " not in text, text
    for word in words:
        assert word in text, text


def test_file_is_executable_and_valid_for_the_bash_of_macos():
    assert os.access(REPO / "wrapped", os.X_OK)
    assert (REPO / "wrapped").read_text().startswith("#!/bin/bash\n")
    subprocess.run(["/bin/bash", "-n", str(REPO / "wrapped")], check=True)


def test_first_run_sets_up_once_then_makes_and_opens_the_report(mac):
    first = mac.run()
    assert first.returncode == 0, first.stderr
    assert mac.calls() == ["venv", "pip requirements.txt", "pip requirements-contacts.txt", "nltk",
                           "main --year 2024 --check", "main --year 2024 --open"]
    assert "numpy" in first.stdout and "<3" not in first.stdout
    second = mac.run()
    assert second.returncode == 0
    assert mac.calls() == ["main --year 2024 --check", "main --year 2024 --open"]
    assert "etting up" not in second.stdout
    assert not list(mac.repo.glob(".wrapped-setup*"))


@pytest.mark.parametrize("now, year", [("2025-01-01T00:05:00", "2024"), ("2025-01-31", "2024"),
                                       ("2025-02-01", "2025"), ("2025-12-31T23:59:00", "2025")])
def test_default_year(mac, now, year):
    mac.run(WRAPPED_NOW=now)
    assert mac.main_args() == ["--year", year, "--open"]


def test_default_year_follows_the_clock(mac):
    mac.run(WRAPPED_NOW="")
    today = dt.date.today()
    assert mac.main_args()[1] in {str(today.year), str(today.year - 1)}


@pytest.mark.parametrize("given, passed", [
    (["--year", "2021"], ["--year", "2021", "--open"]),
    (["--year=2021", "--no-open"], ["--year=2021"]),
    (["--all-time"], ["--all-time", "--open"]),
    (["--all-time", "--open"], ["--all-time", "--open"]),
    (["--iphone", "--year=2021"], ["--iphone", "--year=2021"]),      # the story plays on the phone
])
def test_options_pass_through(mac, given, passed):
    assert mac.run(*given).returncode == 0
    assert mac.main_args() == passed


def test_other_database_can_be_relative_to_the_current_folder(mac):
    shutil.copy(mac.db, mac.elsewhere / "copy.db")
    mac.db.unlink()
    assert mac.run("--db", "copy.db", "--no-open").returncode == 0
    assert mac.main_args() == ["--db", "copy.db", "--year", "2024"]
    assert mac.run("--no-open", WRAPPED_DB=str(mac.elsewhere / "copy.db")).returncode == 0


def test_works_through_symlinks(mac, tmp_path):
    (tmp_path / "one").symlink_to(mac.repo / "wrapped")
    (mac.elsewhere / "two").symlink_to("../one")
    assert mac.run(script=mac.elsewhere / "two").returncode == 0
    assert mac.venv.is_dir()


def test_settings_of_other_python_setups_do_not_leak_in(mac):
    assert "PYTHONPATH=unset" in mac.run(PYTHONPATH="/somewhere", PYTHONHOME="/somewhere").stdout


def test_changed_requirements_update_the_environment_in_place(mac):
    mac.run()
    mac.calls()
    with open(mac.repo / "requirements.txt", "a") as f:
        f.write("something-new\n")
    mac.run()
    calls = mac.calls()
    assert "venv" not in calls and "pip requirements.txt" in calls


@pytest.mark.parametrize("damage", ["unfinished", "dangling", "empty", "file"])
def test_broken_environment_is_rebuilt(mac, damage):
    mac.run()
    mac.calls()
    if damage == "unfinished":
        (mac.venv / ".wrapped-unfinished").touch()
    elif damage == "dangling":
        (mac.venv / "bin" / "python").unlink()
        (mac.venv / "bin" / "python").symlink_to("/nowhere/python3")
    else:
        shutil.rmtree(mac.venv)
        mac.venv.mkdir() if damage == "empty" else mac.venv.write_text("")
    result = mac.run()
    assert result.returncode == 0, result.stderr
    assert "does not fit" in result.stdout
    assert mac.calls()[:2] == ["venv", "pip requirements.txt"]
    mac.run()
    assert "venv" not in mac.calls()


def test_environment_of_the_other_chip_is_rebuilt(mac):
    mac.run()
    mac.calls()
    assert mac.run(FAKE_MACHINE="x86_64").returncode == 0
    assert mac.calls()[:2] == ["venv", "pip requirements.txt"]


def test_an_environment_made_by_hand_is_kept(mac):
    (mac.venv / "bin").mkdir(parents=True)
    shutil.copy(mac.python, mac.venv / "bin" / "python")
    (mac.venv / "mine.txt").touch()
    assert mac.run().returncode == 0
    assert (mac.venv / "mine.txt").exists()
    assert "venv" not in mac.calls()


def test_damaged_package_is_repaired_once(mac):
    mac.run()
    mac.calls()
    (mac.venv / "bin" / "damaged").touch()
    result = mac.run()
    assert result.returncode == 0, result.stderr
    assert "Repairing" in result.stdout
    assert mac.calls().count("venv") == 1


def test_failed_install_says_so_and_the_next_run_recovers(mac):
    assert_plain_failure(mac.run(FAKE_PIP_FAILS="requirements.txt"), "did not finish", "no wheel")
    assert not any(c.startswith("main") for c in mac.calls())
    assert mac.run().returncode == 0


def test_no_internet_is_named_as_the_reason(mac):
    result = mac.run(FAKE_PIP_FAILS="requirements.txt", FAKE_PIP_ERROR="NewConnectionError(...)")
    assert_plain_failure(result, "internet")


def test_contacts_helper_and_word_list_are_optional(mac):
    result = mac.run(FAKE_PIP_FAILS="requirements-contacts.txt", FAKE_NLTK_STATUS="1")
    assert result.returncode == 0
    assert "address book" in result.stdout and "mood" in result.stdout
    assert mac.main_args()


def test_failed_check_shows_the_report_and_stops(mac):
    result = mac.run(FAKE_CHECK_STATUS="1")
    assert_plain_failure(result, "DOCTOR REPORT")
    assert mac.calls()[-1].endswith("--check")
    only = mac.run("--check", FAKE_CHECK_STATUS="1")
    assert only.returncode == 1 and "DOCTOR REPORT" in only.stdout


def test_check_alone_does_not_make_a_report(mac):
    result = mac.run("--check")
    assert result.returncode == 0 and "DOCTOR REPORT" in result.stdout
    assert mac.calls()[-1] == "main --check"


def test_exit_status_of_the_report_is_kept(mac):
    assert mac.run(FAKE_RUN_STATUS="3").returncode == 3


def test_missing_history_is_explained_before_the_setup(mac):
    mac.db.unlink()
    assert_plain_failure(mac.run(), "no Messages history", "sign in")
    assert not mac.venv.exists()


def test_missing_permission_is_explained_before_the_setup(mac):
    mac.db.chmod(0)
    assert_plain_failure(mac.run(), "Full Disk Access", "Privacy_AllFiles", "run ./wrapped again")
    assert not mac.venv.exists()
    remote = mac.run(SSH_CONNECTION="10.0.0.1 1 10.0.0.2 22")
    assert_plain_failure(remote, "Remote Login")


def test_the_iphone_is_mentioned_when_it_gets_something(mac):
    mac.db.chmod(0)
    assert_plain_failure(mac.run("--iphone"), "Your messages stay on this Mac", "take the permission away")
    assert "Nothing leaves" not in mac.run("--iphone").stdout


@pytest.mark.parametrize("version, longer", [("12.7.6", False), ("15.5", False), ("27.0.1", False), ("27.2", False),
                                             ("27.3", True), ("27.3.1", True), ("27.10", True), ("28", True), ("28.0", True), ("", False)])
def test_permission_steps_fit_the_macos_version(mac, version, longer):
    fake = mac.python.parent / "sw_vers"
    fake.write_text(f'#!/bin/bash\necho "{version}"\n')
    fake.chmod(0o755)
    mac.db.chmod(0)
    said = mac.run().stdout + mac.run().stderr
    assert ("Bypass System Protections" in said) == longer and ("Turn on the switch" in said) != longer
    assert "Quit" in said and "run ./wrapped again" in said and "Nothing leaves your Mac" in said


@pytest.mark.parametrize("answer, opened", [("\n", True), ("y\n", True), ("n\n", False)])
def test_offers_to_open_the_settings_page(mac, answer, opened):
    mac.db.chmod(0)
    controller, terminal = pty.openpty()
    try:
        process = subprocess.Popen(mac.command(), env=mac.env, cwd=mac.elsewhere, stdin=terminal, stdout=terminal,
                                   stderr=terminal)
        os.close(terminal)
        os.write(controller, answer.encode())
        output = b""
        while True:
            try:
                chunk = os.read(controller, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
        assert process.wait(timeout=30) == 1
    finally:
        os.close(controller)
    assert b"Open that settings page now?" in output
    assert (b"OPENED x-apple.systempreferences:" in output) is opened


def test_help_needs_no_setup_and_covers_every_option_of_main(mac):
    result = mac.run("--help")
    assert result.returncode == 0 and not mac.venv.exists()
    options = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', (REPO / "main.py").read_text()))
    assert "--year" in options
    for option in options - {"--open"}:  # opening is the default here, --no-open turns it off
        assert option in result.stdout


@pytest.mark.parametrize("args", [["--bogus"], ["--year"], ["--year", "soon"], ["--year="], ["--db"]])
def test_wrong_options_stop_before_the_setup(mac, args):
    assert_plain_failure(mac.run(*args), args[0].rstrip("="))
    assert not mac.venv.exists()


@pytest.mark.parametrize("env", [{"WRAPPED_PYTHON": "/nowhere/python3"}, {"FAKE_VERSION": "3.8"}])
def test_unusable_python_is_explained(mac, env):
    assert_plain_failure(mac.run(**env), "Python 3.9 or newer")
    assert not list(mac.repo.glob(".wrapped-setup*"))


def test_two_runs_at_once_set_up_once(mac):
    env = {**mac.env, "FAKE_PIP_SECONDS": "1"}
    runs = [subprocess.Popen(mac.command("--no-open"), env=env, cwd=mac.elsewhere, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True) for _ in range(2)]
    outputs = [r.communicate(timeout=60)[0] for r in runs]
    assert [r.returncode for r in runs] == [0, 0], outputs
    assert mac.calls().count("venv") == 1
    assert sum("Waiting" in o for o in outputs) == 1


@pytest.mark.parametrize("owner", ["999999", "1"])
def test_lock_of_a_killed_run_is_ignored(mac, owner):
    lock = mac.repo / ".wrapped-setup.lock"
    lock.mkdir()
    (lock / "pid").write_text(owner)
    assert mac.run().returncode == 0
    assert not lock.exists()
