#!/bin/sh
# Makes the disk image that anybody can open without a warning about malicious software. This UPLOADS the app to Apple, after asking.
#
#   ./release.sh                  through the Apple account in Xcode (Xcode > Settings > Apple Accounts)
#   ./release.sh NOTARY_PROFILE   through a password saved once with: xcrun notarytool store-credentials NOTARY_PROFILE
#   CONTINUE=1 ./release.sh ...   the same way as before, but only goes on waiting for the answer. Nothing is built or sent again.
#
# Needs a paid Apple developer account, and its "Developer ID Application" certificate in this Mac's keychain.
# With more than one of those, choose: SIGN="Developer ID Application: NAME (TEAMID)" ./release.sh
# Raise CFBundleVersion in Support/Info.plist for each release. The result is build/Year-in-Yap.dmg.
set -eu
cd "$(dirname "$0")"
[ $# -le 1 ] || { sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 2; }
PROFILE=${1:-} NAME="Year in Yap" OUT=build
APP="$OUT/$NAME.app" DISK="$OUT/Year-in-Yap.dmg" ARCHIVE="$OUT/$NAME.xcarchive"
starts() { code=0; "$APP/Contents/MacOS/$NAME" --no-such-option || code=$?; [ $code = 64 ] || { echo "The app does not start (exit $code)."; exit 1; }; }    # 64: it knows no such option
value() { plutil -extract "$1" raw "$2"; }

if [ -z "${CONTINUE:-}" ]; then
  IDENTITY=${SIGN:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)".*/\1/p' | sort -u)}
  case $IDENTITY in
    *"
"*) echo "More than one Developer ID in this keychain. Choose with SIGN=..."; exit 2 ;;
    "Developer ID Application: "*) ;;
    *) echo "Outside the App Store only a \"Developer ID Application\" certificate works, and there is none in this keychain."; exit 2 ;;
  esac
  # config.py is packed into the app, and it is where people write the names they want left out of their own report
  git show HEAD:config.py | cmp -s - ../config.py || { echo "config.py has local changes. They, and any names in them, would be published. Undo them first."; exit 1; }

  SIGN=$IDENTITY ./build.sh
  rm -f "$DISK"                                               # it comes back at the end, with Apple's approval in it
  codesign --verify --strict --deep "$APP"; starts

  printf 'Send %s %s (%s) to Apple for its check? [y/N] ' "$NAME" "$(value CFBundleShortVersionString Support/Info.plist)" "$(value CFBundleVersion Support/Info.plist)"
  read -r yes; [ "$yes" = y ] || exit 1

  if [ "$PROFILE" ]; then
    ditto -c -k --keepParent --sequesterRsrc "$APP" "$OUT/sent.zip"
    xcrun notarytool submit "$OUT/sent.zip" --keychain-profile "$PROFILE" --output-format plist >"$OUT/notary.plist"
  else
    # Xcode sends what it calls an archive: the app, and a note that says what it is
    TEAM=$(codesign -dv "$APP" 2>&1 | sed -n 's/^TeamIdentifier=//p')
    mkdir -p "$ARCHIVE/Products/Applications" && ditto "$APP" "$ARCHIVE/Products/Applications/$NAME.app"
    python3.14 - "$APP/Contents/Info.plist" "$ARCHIVE/Info.plist" "$OUT/upload.plist" "$IDENTITY" "$TEAM" <<'PY'
import datetime, plistlib, sys
source, archive, options, identity, team = sys.argv[1:]
with open(source, 'rb') as f:
    app = plistlib.load(f)
name = app['CFBundleName']
about = {k: app[k] for k in ('CFBundleIdentifier', 'CFBundleShortVersionString', 'CFBundleVersion')}
about.update(ApplicationPath=f'Applications/{name}.app', Architectures=['x86_64', 'arm64'], SigningIdentity=identity, Team=team)
with open(archive, 'wb') as f:
    plistlib.dump({'ApplicationProperties': about, 'ArchiveVersion': 2, 'CreationDate': datetime.datetime.now(), 'Name': name, 'SchemeName': name}, f)
with open(options, 'wb') as f:
    plistlib.dump({'method': 'developer-id', 'destination': 'upload', 'teamID': team,
                   'signingStyle': 'manual', 'signingCertificate': 'Developer ID Application'}, f)
PY
    xcodebuild -exportArchive -archivePath "$ARCHIVE" -exportPath "$OUT/sent" -exportOptionsPlist "$OUT/upload.plist" >"$OUT/upload.log" 2>&1 || {
      tail -15 "$OUT/upload.log"; echo "Xcode could not send it. Is the account in Xcode > Settings > Apple Accounts signed in?"; exit 1; }
  fi
  echo "Sent. Apple usually answers within minutes, the first time it can take much longer."
fi

later="Go on later with: CONTINUE=1 ./release.sh $PROFILE
Do not run build.sh or a plain release.sh before that: they delete what was sent."
if [ "$PROFILE" ]; then
  [ -s "$OUT/notary.plist" ] || { echo "Nothing was sent from here with a password profile."; exit 1; }
  id=$(value id "$OUT/notary.plist")
  xcrun notarytool wait "$id" --keychain-profile "$PROFILE" || true                    # says no with its exit code too: the next line has the answer
  xcrun notarytool info "$id" --keychain-profile "$PROFILE" --output-format plist >"$OUT/answer.plist" || { echo "$later"; exit 1; }
  case $(value status "$OUT/answer.plist") in
    Accepted) ;;
    "In Progress") echo "No answer yet. $later"; exit 1 ;;
    *) xcrun notarytool log "$id" --keychain-profile "$PROFILE"; echo "Apple did not accept it."; exit 1 ;;
  esac
  xcrun stapler staple "$APP"                                 # so it also opens on a Mac that is offline
else
  [ -d "$ARCHIVE" ] || { echo "Nothing was sent from here through Xcode."; exit 1; }
  rm -rf "$OUT/checked"; tries=0 last=
  until xcodebuild -exportNotarizedApp -archivePath "$ARCHIVE" -exportPath "$OUT/checked" >"$OUT/checked.log" 2>&1; do
    # A no is final. Everything else, a lost connection too, may still become a yes: show it and keep asking
    if grep -qi 'notarization failed\|notarization log\|been uploaded' "$OUT/checked.log"; then tail -15 "$OUT/checked.log"; echo "No approval: see above."; exit 1; fi
    now=$(grep -v '^$' "$OUT/checked.log" | tail -2 | head -1); [ "$now" = "$last" ] || echo "$now"; last=$now
    tries=$((tries + 1)); [ $tries -lt 120 ] || { echo "No answer yet. $later"; exit 1; }
    sleep "${PAUSE:-30}"
  done
  rm -rf "$APP"; ditto "$OUT/checked/$NAME.app" "$APP"        # the same app with Apple's approval attached
fi

xcrun stapler validate "$APP"
codesign --verify --strict --deep "$APP"; starts
spctl --assess --type execute --verbose=2 "$APP"              # should say: accepted, source=Notarized Developer ID
# Around the app with the approval. The image has none of its own, and needs none, but it has to be signed: see disk.sh
./disk.sh "$APP" "$DISK"
codesign -dvv "$DISK" 2>&1 | grep -q '^Authority=Developer ID Application: ' || { rm -f "$DISK"; echo "The disk image is not signed with a Developer ID."; exit 1; }
shasum -a 256 "$DISK"; du -h "$DISK" | cut -f1
echo "Ready: $DISK. How to publish it: \"Releasing\" in README.md."
