#!/usr/bin/env python3
"""Makes the shortcut that hands the messages to the app.

    python3 ios/Tools/make_shortcut.py --sign       # ios/Wrapped/Resources/Count my texts.shortcut, for your build
    python3 ios/Tools/make_shortcut.py --print      # its actions, to read

It is a loop: ask the app what to look for, look, hand over what was found. The app decides everything else, so that nobody ever has to
add a newer one. When you do change it, count up VERSION here and Shortcut.version in the app.

iOS only accepts a signed shortcut. --sign does that with Apple's "shortcuts sign", which sends this file (nothing else) to Apple and
needs a Mac with an Apple Account. iOS finds the app by the team that signs it, so choose the team in Xcode first.

What was learned the hard way, by us and by others who do the same:
- Fields go over as one text each. iOS refuses long lists, and everything that comes from a person in Contacts.
- "as text" straight into "Combine Text". Through a variable, or without "as text", the texts of 100 messages take 40 times as long.
- A list leaves out empty fields, such as the text of a photo. The app sees that and asks for the messages themselves as texts: that is
  their text again, and never missing. If that does not line up either, it asks for them one by one, which is slow.
- Small searches: the time for the names grows with the square of their number. 400 messages take 17 times as long as 100.
- The first search should find the most. iOS remembers how many messages it was allowed to share, and asks again when there are far more.
- Nothing of a chat but its name. On iOS 26 asking for its people stops the shortcut.
- Texts are compared, never numbers. A number in an "If" is sometimes nothing.
- The last action has no result. Otherwise iOS asks whether the app may have that, too.
"""
import argparse
import plistlib
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

VERSION = "1"
# iOS asks: Allow "Count my texts" to share 150 messages with "Wrapped"?
NAME, APP = "Count my texts", "Wrapped"
IOS = Path(__file__).resolve().parents[1]
FILE = IOS / f"Wrapped/Resources/{NAME}.shortcut"
BUNDLE = "io.github.gokul2003.wrapped"
MESSAGES = {"BundleIdentifier": "com.apple.MobileSMS", "Name": "Messages", "TeamIdentifier": "0000000000"}
# The same as in Handover.swift and ReadingPlan.swift
BETWEEN_MESSAGES, BETWEEN_FIELDS, MOST = "\u241e", "\u241f", 150
IS, AFTER, BEFORE = 4, 2, 0
HOLE = "\ufffc"
# What goes over. The last one only when the messages are put together one by one
FIELDS = ("Dates", "People", "Chats", "Texts", "Kinds", "Rows")


def output(action, *of):
    return dict(Type="ActionOutput", OutputUUID=action, OutputName="Result", **aggrandized(of))


def variable(name, *of):
    return dict(Type="Variable", VariableName=name, **aggrandized(of))


def aggrandized(of):
    """`of`: a property of a message, or "text" to make a text of it."""
    if not of:
        return {}
    return {"Aggrandizements": [dict(Type="WFCoercionVariableAggrandizement", CoercionItemClass="WFStringContentItem") if name == "text"
                                else dict(Type="WFPropertyVariableAggrandizement", PropertyName=name) for name in of]}


def value(reference):
    return dict(Value=reference, WFSerializationType="WFTextTokenAttachment")


def text(*parts):
    string, holes = "", {}
    for part in parts:
        if isinstance(part, str):
            string += part
        else:
            holes["{%d, 1}" % (len(string.encode("utf-16-le")) // 2)] = part
            string += HOLE
    return dict(Value=dict(string=string, **({"attachmentsByRange": holes} if holes else {})), WFSerializationType="WFTextTokenString")


class Shortcut:
    def __init__(self, app, messages=MESSAGES):
        self.app, self.messages, self.actions, self.depth = app, messages, [], 0

    def add(self, name, **parameters):
        """Returns the id of the action, for `output`."""
        me = str(uuid.uuid4()).upper()
        name = name if name.startswith("com.") or name.startswith("io.") else f"is.workflow.actions.{name}"
        self.actions.append(dict(WFWorkflowActionIdentifier=name, WFWorkflowActionParameters=dict(UUID=me, **parameters)))
        return me

    def step(self, intent, **parameters):
        """One of the steps that the app does itself, see ios/Wrapped/Reading/Steps.swift."""
        about = dict(self.app, AppIntentIdentifier=intent, ActionRequiresAppInstallation=True)
        return self.add(f"{self.app['BundleIdentifier']}.{intent}", AppIntentDescriptor=about, **parameters)

    def set(self, name, reference):
        self.add("setvariable", WFVariableName=name, WFInput=value(reference))

    def block(self, kind, body, otherwise=None, **parameters):
        group = str(uuid.uuid4()).upper()
        self.add(kind, GroupingIdentifier=group, WFControlFlowMode=0, **parameters)
        body()
        if otherwise:
            self.add(kind, GroupingIdentifier=group, WFControlFlowMode=1)
            otherwise()
        return self.add(kind, GroupingIdentifier=group, WFControlFlowMode=2)

    def when(self, name, word, body, otherwise=None):
        self.block("conditional", body, otherwise, WFCondition=IS, WFConditionalActionString=word,
                   WFInput=dict(Type="Variable", Variable=value(variable(name, "text"))))

    def repeat(self, times, body):
        self.depth += 1
        self.block("repeat.count", body, WFRepeatCount=times)
        self.depth -= 1

    def each(self, reference, body):
        """`body` gets the name of the variable with the item. Returns the results of the last action in it."""
        self.depth += 1
        item = "Repeat Item" + (f" {self.depth}" if self.depth > 1 else "")
        results = self.block("repeat.each", lambda: body(item), WFInput=value(reference))
        self.depth -= 1
        return results

    def find(self, start, end):
        about = dict(self.messages, AppIntentIdentifier="MessageEntity", ActionRequiresAppInstallation=True)
        rows = [dict(Property="date", Operator=operator, Removable=True, Values=dict(Date=value(variable(name)))) for operator, name in ((AFTER, start), (BEFORE, end))]
        return self.add(f"{self.messages['BundleIdentifier']}.MessageEntity", AppIntentDescriptor=about, WFContentItemLimitEnabled=True, WFContentItemLimitNumber=MOST,
                        WFContentItemSortProperty="date", WFContentItemSortOrder="Latest First",
                        WFContentItemFilter=dict(WFSerializationType="WFContentPredicateTableTemplate", Value=dict(
                            WFActionParameterFilterPrefix=1, WFContentPredicateBoundedDate=False, WFActionParameterFilterTemplates=rows)))

    def date(self, reference):
        return self.add("format.date", WFDateFormatStyle="ISO 8601", WFISO8601IncludeTime=True, WFDate=text(reference))

    def joined(self, name, reference):
        """One text out of a list, in the variable `name`."""
        self.set(name, output(self.add("text.combine", WFTextSeparator="Custom", WFTextCustomSeparator=BETWEEN_MESSAGES, text=value(reference))))


def build(app, messages=MESSAGES):
    s = Shortcut(app, messages)

    def part():
        s.set("Step", output(s.step("NextPart", run=text(variable("Run")))))
        s.when("Step", "done", lambda: s.add("exit"))
        s.when("Step", "rest", lambda: s.add("delay", WFDelayTime=8), read)

    def read():
        # Only some of them get a new text now, and the last ones would take up memory
        nothing = s.add("gettext", WFTextActionText="")
        for name in FIELDS:
            s.set(name, output(nothing))
        s.set("Start", output(s.step("PartStart")))
        s.set("End", output(s.step("PartEnd")))
        s.set("Found", output(s.find("Start", "End")))
        s.set("Count", output(s.add("count", WFCountType="Items", Input=value(variable("Found")))))
        s.when("Step", "one", one_by_one, by_field)
        # One action for both ways, because iOS asks once for every action
        s.step("KeepPart", run=text(variable("Run")), count=value(variable("Count")), **{name.lower(): text(variable(name)) for name in FIELDS})

    def by_field():
        s.joined("Dates", output(s.date(variable("Found", "date"))))
        for name, field in (("People", "author"), ("Chats", "conversation"), ("Kinds", "messageType")):
            s.joined(name, variable("Found", field, "text"))
        s.when("Step", "whole", lambda: s.joined("Texts", variable("Found", "text")), lambda: s.joined("Texts", variable("Found", "body", "text")))

    def one_by_one():
        def line(item):
            at = output(s.date(variable(item, "date")))
            fields = [at, *(variable(item, field) for field in ("author", "conversation", "messageType", "body"))]
            s.add("gettext", WFTextActionText=text(*[x for field in fields for x in (field, BETWEEN_FIELDS)][:-1]))
        s.joined("Rows", output(s.each(variable("Found"), line)))

    s.add("comment", WFCommentActionText=f"This hands your messages to the {APP} app on this iPhone, which counts them. They go nowhere else. Start it in the app, and keep its name.")
    s.set("Run", output(s.step("StartReading", version=VERSION)))
    # A loop keeps the results of all its rounds until it ends, so a short one is inside a long one
    s.repeat(100, lambda: s.repeat(20, part))
    s.add("nothing")
    return dict(WFWorkflowActions=s.actions, WFWorkflowClientVersion="5206.0.3", WFWorkflowMinimumClientVersion=900, WFWorkflowMinimumClientVersionString="900",
                WFWorkflowIcon=dict(WFWorkflowIconStartColor=4282601983, WFWorkflowIconGlyphNumber=59414), WFWorkflowImportQuestions=[], WFWorkflowTypes=[],
                WFQuickActionSurfaces=[], WFWorkflowInputContentItemClasses=[], WFWorkflowOutputContentItemClasses=[], WFWorkflowHasOutputFallback=False,
                WFWorkflowHasShortcutInputVariables=False)


def readable(shortcut):
    """The actions as an indented list."""
    depth = 0
    for action in shortcut["WFWorkflowActions"]:
        parameters = dict(action["WFWorkflowActionParameters"])
        mode = parameters.get("WFControlFlowMode")
        depth -= mode in (1, 2)
        about = {k: v for k, v in parameters.items() if k not in ("UUID", "GroupingIdentifier", "AppIntentDescriptor", "WFControlFlowMode")}
        yield "  " * depth + action["WFWorkflowActionIdentifier"].split(".")[-1] + {1: " otherwise", 2: " end"}.get(mode, "") + (f" {about}" if about else "")
        depth += mode in (0, 1)


def chosen_team():
    """The team that was chosen in Xcode, or in Local.xcconfig."""
    for file in (IOS / "Config/Local.xcconfig", IOS / "Wrapped.xcodeproj/project.pbxproj"):
        teams = re.findall(r'^\s*DEVELOPMENT_TEAM = "?([A-Z0-9]{10})"?;?\s*$', file.read_text(encoding="utf-8"), re.M) if file.exists() else []
        if teams:
            return teams[0]
    return ""


def main():
    parser = argparse.ArgumentParser(description="Make the shortcut that hands the messages to the iPhone app.")
    parser.add_argument("--team", default=chosen_team(), help="the id of the team that signs the app: ten letters and digits (default: the one chosen in Xcode)")
    parser.add_argument("--bundle", help=f"the bundle id of the app (default: {BUNDLE}. and the team)")
    parser.add_argument("--to", type=Path, default=FILE)
    parser.add_argument("--sign", action="store_true", help="let Apple sign it, so that an iPhone accepts it")
    parser.add_argument("--print", action="store_true", dest="shows")
    args = parser.parse_args()
    if args.sign and not args.team:
        parser.error("choose the team that signs the app first: in Xcode under Signing & Capabilities, or here with --team")
    app = dict(BundleIdentifier=args.bundle or f"{BUNDLE}.{args.team or 'local'}", Name=APP, TeamIdentifier=args.team or "0000000000")
    shortcut = build(app)
    if args.shows:
        print("\n".join(readable(shortcut)))
        return
    with tempfile.TemporaryDirectory() as folder:
        plain = Path(folder) / f"{NAME}.shortcut"
        plain.write_bytes(plistlib.dumps(shortcut, fmt=plistlib.FMT_BINARY))
        if args.sign:
            signed = Path(folder) / "signed.shortcut"
            if subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", plain, "--output", signed]).returncode or not signed.exists():
                sys.exit("Apple did not sign it. Is this Mac signed in to an Apple Account?")
            plain = signed
        args.to.write_bytes(plain.read_bytes())
    print(f"{args.to}: {len(shortcut['WFWorkflowActions'])} actions for {app['BundleIdentifier']}" + ("" if args.sign else ", not signed: an iPhone will not accept it"))


if __name__ == "__main__":
    main()
