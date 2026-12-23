#!/bin/sh
# The hidden self test, in every situation we can make without a person: sh test/selftest.sh [FAKEMAC_PY] [quick]
# Everybody in it is invented. It opens no dialog and reads nothing of this Mac. Needs ./build.sh test to have run, and looks
# at the app from ./build.sh as well if that is there.
# PART=2/5: only the 2nd of 5 parts. Parts can run at the same time (the memory each one reports then includes the others).
# SHOTS=/some/folder: also draws every screen into it.
# NATIVE=/path/to/python with pandas: also compares every number with the same code run outside the app.
set -u
cd "$(dirname "$0")/.."
FAKEMAC=${1:-../tests/fakemac.py} QUICK=${2:-} PART=${PART:-1/1}
FAKEMAC=${FAKEMAC:-../tests/fakemac.py}
IN="Year in Yap.app/Contents/MacOS/Year in Yap" part=${PART%/*} parts=${PART#*/} n=0 ran=
[ "$part" -ge 1 ] && [ "$part" -le "$parts" ] || { echo "PART is 1/5, 2/5, 3/5, 4/5 or 5/5, for example."; exit 2; }
T=$(mktemp -d "$PWD/build-test/test.XXXXXX") APP="$PWD/build-test/$IN" bad=0
cleanup() { hdiutil detach "$T/disk" -quiet 2>/dev/null; [ -n "${server:-}" ] && kill "$server" 2>/dev/null; [ -n "${writer:-}" ] && kill "$writer" 2>/dev/null; chmod -RN "$T" 2>/dev/null; chmod -R u+rwX "$T"; chflags -R nouchg "$T"; rm -rf "$T"; }
trap cleanup EXIT

make_mac() { python3.14 test/make_mac.py "$FAKEMAC" "$@" 2>"$T/made" || { cat "$T/made"; exit 1; }; }
copies() { find "${TMPDIR:-/tmp}" -maxdepth 2 -name 'chat.db*' 2>/dev/null | sort; }      # only names, and only in the temporary folder
next() { [ $(((n + 1) % parts)) = $((part % parts)) ]; }                                   # is the next situation in this part?
run() {      # run NAME HOME [options]: with a time limit, output kept in $T/log, and nothing may stay in the temporary folder
  ran=; next && ran=yes; n=$((n + 1)); [ "$ran" ] || return 0
  name=$1 home=$2; shift 2; echo; echo "== $name"
  copies >"$T/copies"
  python3.14 test/watch.py "$T/watch" perl -e 'alarm shift; exec @ARGV' 900 "$APP" --self-test "$home" --now "$NOW" --zone "$ZONE" "$@" >"$T/log" 2>&1
  code=$?
  cat "$T/log" "$T/watch"; [ $code = 0 ] || bad=$((bad + 1))
  copies | comm -13 "$T/copies" - >"$T/left"; [ ! -s "$T/left" ] || { echo "WRONG  left behind:"; cat "$T/left"; bad=$((bad + 1)); }
}

same() {     # same NAME NUMBERS ADDRESSBOOK: the app's numbers against the same code run natively
  [ "$ran" ] || return 0
  [ -n "${NATIVE:-}" ] || { echo "       (NATIVE is not set: not compared with a native run)"; return; }
  mkdir -p "$T/native"
  for y in 2026 2025 all; do
    PYTHONDONTWRITEBYTECODE=1 "$NATIVE" test/native_run.py build-test/engine/code "$T/mac/Library/Messages/chat.db" "$3" "$T/native" $y "$NOW" "$ZONE" >"$T/made" 2>&1 &&
      python3.14 test/same.py "$T/native/native_$y.json" "$2/numbers_$y.json" "$1 $y" || { bad=$((bad + 1)); tail -1 "$T/made"; }
  done
}

set -- $(make_mac "$T/mac"); ZONE=$1 NOW=$2; cat "$T/made"
python3.14 test/make_vcf.py "$T/mac/Library/Application Support/AddressBook" "$T/cards.vcf" >/dev/null
python3.14 test/make_vcf.py "$T/mac/Library/Application Support/AddressBook" "$T/pictures.vcf" all >/dev/null

run "everything allowed" "$T/mac" --cards "$T/cards.vcf" --out "$T/with"
same "with Contacts" "$T/with" "$T/mac/Library/Application Support/AddressBook"
run "Contacts refused" "$T/mac" --out "$T/without"
mkdir "$T/nobody"; same "without Contacts" "$T/without" "$T/nobody"
run "chat.db refused at first, then allowed" "$T/mac" --cards "$T/cards.vcf" --try refused
run "chat.db-wal refused at first, then allowed" "$T/mac" --cards "$T/cards.vcf" --try wal
run "other folders called Messages" "$T/mac" --cards "$T/cards.vcf" --try elsewhere
run "Attachments closed" "$T/mac" --cards "$T/cards.vcf" --try photos ${SHOTS:+--out "$SHOTS/photos"}
run "group photos not on this Mac" "$T/mac" --cards "$T/cards.vcf" --try gone
run "too much for the engine, or for the Mac" "$T/mac" --cards "$T/cards.vcf" --try died

chflags uchg "$T/mac/Library/Messages/chat.db" "$T/mac/Library/Messages/chat.db-wal"
run "chat.db locked in Finder, and everybody has a picture" "$T/mac" --cards "$T/pictures.vcf"
chflags nouchg "$T/mac/Library/Messages/chat.db" "$T/mac/Library/Messages/chat.db-wal"
mkdir "$T/mac/sticky"; chmod +a "everyone deny delete,delete_child,file_inherit,directory_inherit" "$T/mac/sticky"
run "a copy that cannot be deleted" "$T/mac" --cards "$T/cards.vcf" --try leftover
[ -z "$ran" ] || echo "       $(ls "$T/mac/sticky" | wc -l | tr -d ' ') copy was kept back by the folder made for it, as it should be"

if next; then make_mac "$T/one" --one >/dev/null; fi
run "a single message" "$T/one" --cards "$T/cards.vcf" --try one
if next; then make_mac "$T/steady" --steady >/dev/null; fi
run "one person was number one in every month" "$T/steady" --cards "$T/pictures.vcf" --try steady

if next; then hdiutil create -quiet -size 60m -fs HFS+ -volname wrappedtest "$T/disk.dmg" && mkdir "$T/disk" && hdiutil attach -quiet -nobrowse -mountpoint "$T/disk" "$T/disk.dmg" && cp -R "$T/mac/." "$T/disk/"; fi
run "history on a disk that cannot freeze files" "$T/disk" --cards "$T/cards.vcf"

if next; then cp -R "$T/mac" "$T/busy"; python3.14 test/writer.py "$T/busy/Library/Messages/chat.db" & writer=$!; sleep 1; fi
run "Messages writes and tidies up all the time" "$T/busy" --cards "$T/cards.vcf"
[ -z "${writer:-}" ] || { kill $writer; wait $writer 2>/dev/null; writer=; }

if next; then python3.14 test/listen.py "$T/heard" & server=$!; for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/heard" ] && break; sleep .2; done; fi
run "tries to reach the network" "$T/mac" --cards "$T/cards.vcf" --leak "$(head -1 "$T/heard" 2>/dev/null)"
if [ "$ran" ]; then
  sleep 3; tail -n +2 "$T/heard" | grep -v '^control/' | sort -u >"$T/app"      # from the app nothing may come, not even a connection
  echo "arrived from the open view: $(grep -o '^control/.*' "$T/heard" | sort -u | cut -c9- | tr '\n' ' ')| from the app: $(tr '\n' ' ' <"$T/app" | grep . || echo nothing)"
  [ "$(grep -o '^control/.*' "$T/heard" | sort -u | wc -l)" -eq 8 ] && [ ! -s "$T/app" ] || { echo "WRONG"; bad=$((bad + 1)); }
  kill $server; wait $server 2>/dev/null; server=
fi

[ -z "${SHOTS:-}" ] || run "every screen" "$T/mac" --cards "$T/cards.vcf" --out "$SHOTS/screens" --screens
if [ "$QUICK" != quick ]; then
  if next; then make_mac "$T/big" --extra 860000 >/dev/null; cat "$T/made"; fi
  run "a very large history" "$T/big" --cards "$T/cards.vcf"
fi

# The app people get. Every option but --can-read ends it at once, so nothing opens here.
if [ -x "build/$IN" ] && [ "$part" = 1 ]; then
  echo; echo "== the app people get"
  s=$(strings -a "build/$IN" | grep -ci "self-test\|selftest"); m=$(nm "build/$IN" 2>/dev/null | grep -ci selftest)
  [ "$s$m" = 00 ] && echo "ok     no trace of the self test" || { echo "WRONG  $s strings and $m symbols of the self test"; bad=$((bad + 1)); }
  [ "$s$m" = 00 ] && for option in --self-test --anything; do
    code=0; perl -e 'alarm shift; exec @ARGV' 20 "build/$IN" $option "$T/mac" --now "$NOW" --zone "$ZONE" --out "$T/stolen" || code=$?
    [ $code = 64 ] && [ ! -e "$T/stolen" ] && echo "ok     $option: ends at once, writes nothing" || { echo "WRONG  $option: exit $code"; bad=$((bad + 1)); }
  done
fi
echo; [ $bad = 0 ] && echo "ALL PASSED" || { echo "$bad FAILED"; exit 1; }
