#!/bin/sh
# The card over the open panel (Sources/Card.swift), with a real panel on an invented folder. Worth a run on every new macOS.
#
#   sh test/card.sh          about 20 seconds: where do clicks land?
#   sh test/card.sh live     moves the pointer and types by itself, for about 50 seconds
#
# Both come to the front. Hands off meanwhile, and not with a locked screen.
#
# SHOTS=/some/folder also keeps pictures. The terminal needs Accessibility for "live", and Screen Recording to see whether the two
# buttons are drawn in full. Only the test's own windows are ever in a picture.
set -eu
cd "$(dirname "$0")/.."
T=$(mktemp -d "${TMPDIR:-/tmp}/card.XXXXXX"); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/Library/Messages/Attachments" "$T/Library/Messages/StickerCache" "$T/Library/Messages/Sync"
echo invented >"$T/Library/Messages/chat.db"
swiftc -swift-version 5 -parse-as-library -module-name tryout -target "$(uname -m)-apple-macos14.0" -o "$T/tryout" $(ls Sources/*.swift | grep -v main.swift) test/CardTest.swift
"$T/tryout" "$T/Library/Messages" "$@"
