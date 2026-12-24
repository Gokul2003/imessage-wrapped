#!/bin/sh
# ./disk.sh APP FILE.dmg      makes the file people download, around a finished app. build.sh and release.sh use it.
# An app is a folder, and a browser can only download single files. A disk image is the usual way out: it opens a window with the
# app in it, and beside it stands what to do (Support/disk.swift). The app runs right from there, nothing has to be copied.
set -eu
cd "$(dirname "$0")"
APP=${1%/} FILE=$2 TOOLS=engine/cache/disk
NAME=$(basename "$APP" .app)
T=$(mktemp -d "${TMPDIR:-/tmp}/disk.XXXXXX"); NEW="$T/new.dmg"
tidy() {     # after Ctrl-C too: nothing of this stays attached
  for disk in $(hdiutil info 2>/dev/null | awk -v t="/${T##*/}/" '/^image-path/ {ours = index($0, t)} ours && /^\/dev\/disk/ {print $1; ours = 0}'); do
    hdiutil detach "$disk" -force -quiet || :
  done
  rm -rf "$T"
}
trap tidy EXIT
rm -f "$FILE"                              # it only comes back when everything below was right

# dmgbuild writes the settings of the window without asking Finder. Exactly the files named in Support/disk.txt, downloaded once
cmp -s Support/disk.txt "$TOOLS/disk.txt" && "$TOOLS/bin/python" -c 'import dmgbuild' 2>/dev/null || {
  rm -rf "$TOOLS"; python3.14 -m venv "$TOOLS"
  "$TOOLS/bin/python" -m pip install --quiet --disable-pip-version-check --no-deps --only-binary :all: --require-hashes -r Support/disk.txt
  cp Support/disk.txt "$TOOLS/"
}
swiftc -swift-version 5 -parse-as-library -target "$(uname -m)-apple-macos13.0" -o "$T/draw" Support/disk.swift
"$T/draw" "$T"
ditto --norsrc --noextattr --noacl "$APP" "$T/$NAME.app"        # without what this Mac has noted down on its own copy
"$TOOLS/bin/python" -m dmgbuild -s Support/disk.py -D app="$T/$NAME.app" -D picture="$T/window.png" "$NAME" "$NEW" >"$T/log" 2>&1 || {
  tail -5 "$T/log"; echo "The disk image was not made."; exit 1; }

# Signed by whoever signed the app, so that browsers see who made it. Without a Developer ID not at all: macOS opens a downloaded
# image that is not signed, but it blocks one with an ad hoc signature
SIGN=$(codesign -dvv "$APP" 2>&1 | sed -n 's/^Authority=\(Developer ID Application: .*\)/\1/p')
[ -z "$SIGN" ] || codesign --force --timestamp --sign "$SIGN" --identifier "$(plutil -extract CFBundleIdentifier raw "$APP/Contents/Info.plist").disk" "$NEW"

# What people get: it opens, and the app in it is the same to the last byte
mkdir "$T/disk"
hdiutil attach "$NEW" -verify -readonly -nobrowse -mountpoint "$T/disk" >"$T/log" 2>&1 || { tail -2 "$T/log"; echo "The new disk image does not open."; exit 1; }
diff -r "$APP" "$T/disk/$NAME.app"
codesign --verify --strict --deep "$T/disk/$NAME.app"
hdiutil detach "$T/disk" -quiet || { sleep 3; hdiutil detach "$T/disk" -force -quiet; }
mv "$NEW" "$FILE"
