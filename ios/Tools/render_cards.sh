#!/bin/bash
# Draws the cards as pictures, on the Mac and without a simulator: how they look on other phones, and how they move.
#   ios/Tools/render_cards.sh --to FOLDER [--story STORY.json] [--phones pro,se,max,duo] [--cards total,split]
#                             [--times 0.1,0.3,0.6,1] [--scale 2]
# Without --times it draws the final state. With --times it draws the card that many seconds after it appeared.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
folder=""; story=""
for ((i = 1; i < $#; i++)); do
  next=$((i + 1))
  [[ "${!i}" == --to ]] && folder="${!next}"
  [[ "${!i}" == --story ]] && story="${!next}"
done
[[ -n "$folder" ]] || { sed -n '2,5p' "$0"; exit 2; }
mkdir -p "$folder"
tool="$folder/.render_cards"
sources=("$here"/Wrapped/{Model,Design,Cards}/*.swift "$here"/Wrapped/Player/{Deck,CardSpace,StoryPicture,StoryPlayer,StoryHeader,TouchGate}.swift "$here/Tools/render_cards.swift")
newest="$(ls -t "${sources[@]}" | head -1)"
if [[ ! -x "$tool" || "$newest" -nt "$tool" ]]; then
  xcrun swiftc -swift-version 6 -target "$(uname -m)-apple-macos26.0" -parse-as-library -o "$tool" "${sources[@]}"
fi
[[ -n "$story" ]] || set -- "$@" --story "$here/Wrapped/Resources/Example.json"
"$tool" "$@"
