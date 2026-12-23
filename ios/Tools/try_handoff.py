#!/usr/bin/env python3
"""Tries the hand-off for real: iphone.py on this Mac, and the app in a simulator.

    python3 ios/Tools/try_handoff.py [--simulator NAME_OR_ID] [--story FILE]

The UI test plays the person with the phone. This script plays the person at the Mac: it types the number that the test
read from the screen. By default the story is the invented example of the app.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IOS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(IOS.parent))
import iphone  # noqa: E402

options = argparse.ArgumentParser(description=__doc__.split("\n")[0])
options.add_argument("--simulator", default="iPhone 17e")
options.add_argument("--story", default=str(IOS / "Wrapped/Resources/Example.json"))
options.add_argument("--derived-data", default=str(IOS / "build"))
options.add_argument("--action", default="test", help="test, or test-without-building when it is built already")
options = options.parse_args()

is_id = len(options.simulator) == 36 and options.simulator.count("-") == 4
with tempfile.TemporaryDirectory() as folder:
    number = Path(folder) / "number"
    test = subprocess.Popen(
        ["xcodebuild", options.action, "-quiet", "-project", str(IOS / "Wrapped.xcodeproj"), "-scheme", "Wrapped",
         "-destination", "platform=iOS Simulator,%s=%s" % ("id" if is_id else "name", options.simulator),
         "-derivedDataPath", options.derived_data, "-only-testing:WrappedUITests/HandoffTests"],
        env={**os.environ, "TEST_RUNNER_WRAPPED_NUMBER_FILE": str(number)})

    def read(prompt):
        while not number.exists():
            if test.poll() is not None:
                sys.exit("The test ended before a number was on the screen.")
            time.sleep(0.1)
        typed = number.read_text()
        number.unlink()
        print(prompt + typed)
        return typed

    try:
        iphone.send(json.loads(Path(options.story).read_text(encoding="utf-8")), read)
    except BaseException:
        test.terminate()
        raise
    failed = test.wait()
    print("The test %s." % ("failed" if failed else "passed: the story came over, was still there after a new start, and could be deleted"))
    sys.exit(failed)
