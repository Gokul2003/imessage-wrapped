#!/bin/sh
# ./build.sh        builds "build/Year in Yap.app" and the zip to download
# ./build.sh test   builds build-test/ instead, for test/selftest.sh: the same app with the self test in it. Never give that one away.
# Needs Xcode's command line tools and Python 3.14 (the version inside the engine). Signs ad hoc unless told otherwise.
#   SIGN="Developer ID Application: ..."   sign with that identity (release.sh does this)
set -eu
cd "$(dirname "$0")"
SIGN=${SIGN:--} NAME="Year in Yap"
case ${1:-} in
  "") OUT=build TEST= ;;
  test) OUT=build-test TEST="-D SELFTEST test/SelfTest.swift" ;;
  *) sed -n '2,5s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
APP="$OUT/$NAME.app" ZIP="$OUT/Year-in-Yap.zip"
rm -rf "$OUT" && mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/web"

# The engine: this repository's own Python code, and what it needs to run inside the app
python3.14 engine/build.py --cache "$PWD/engine/cache" --out "$PWD/$OUT/engine" >"$OUT/engine.log"; tail -1 "$OUT/engine.log"
WEB="$APP/Contents/Resources/web"
mkdir "$WEB/engine"
for f in $(python3.14 -c 'import json, sys; print(*json.load(open(sys.argv[1]))["assets"], "manifest.json")' "$OUT/engine/manifest.json"); do cp "$OUT/engine/$f" "$WEB/engine/"; done
cp "$OUT/engine/LICENSES.txt" "$APP/Contents/Resources/"
cp web/app.css web/app.js web/files.js "$WEB/"
cp web/everyframe.js "$APP/Contents/Resources/"
# The story's own scripts, by their hashes, are the only inline ones the page may run
python3.14 - "$OUT/engine/policy.txt" "$WEB/index.html" <<'PY'
import sys
hashes, page = open(sys.argv[1]).read(), open('web/index.html', encoding='utf-8').read()
assert hashes.startswith("'sha256-") and page.count('{{STORY_SCRIPTS}}') == 1
open(sys.argv[2], 'w', encoding='utf-8').write(page.replace('{{STORY_SCRIPTS}}', hashes))
PY

# The shell, for both kinds of Mac
for arch in arm64 x86_64; do
  swiftc -swift-version 5 -O -whole-module-optimization -target $arch-apple-macos13.0 -o "$OUT/$arch" Sources/*.swift $TEST
done
lipo -create "$OUT/arm64" "$OUT/x86_64" -output "$APP/Contents/MacOS/$NAME"
strip -rSTx "$APP/Contents/MacOS/$NAME" 2>/dev/null || true
cp Support/Info.plist "$APP/Contents/"
# Its own identifier, so that the test build never shares settings or permissions with the real app
[ -z "$TEST" ] || plutil -replace CFBundleIdentifier -string "$(plutil -extract CFBundleIdentifier raw Support/Info.plist).test" "$APP/Contents/Info.plist"

# The icon
mkdir "$OUT/icon.iconset"
for s in 16 32 128 256 512; do
  sips -s format png -z $s $s Support/icon.svg --out "$OUT/icon.iconset/icon_${s}x$s.png" >/dev/null
  sips -s format png -z $((s * 2)) $((s * 2)) Support/icon.svg --out "$OUT/icon.iconset/icon_${s}x$s@2x.png" >/dev/null
done
iconutil -c icns "$OUT/icon.iconset" -o "$APP/Contents/Resources/icon.icns"

stamp=--timestamp; [ "$SIGN" = - ] && stamp=--timestamp=none
codesign --force --options runtime $stamp --entitlements Support/app.entitlements --sign "$SIGN" "$APP"
codesign --verify --strict "$APP"
rm -rf "$OUT/arm64" "$OUT/x86_64" "$OUT/icon.iconset"
lipo -archs "$APP/Contents/MacOS/$NAME"
[ -z "$TEST" ] || exit 0
# The one thing that must never get out: a way to write somebody's story to a folder without asking
! strings -a "$APP/Contents/MacOS/$NAME" | grep -i "self-test\|selftest" || { echo "The self test is in the app people get."; exit 1; }
ditto -c -k --keepParent --sequesterRsrc "$APP" "$ZIP"
du -h "$ZIP" | cut -f1
