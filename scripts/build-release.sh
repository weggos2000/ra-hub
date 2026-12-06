#!/bin/sh
# Builds dist/RAHub-v<version>.zip: unzip it into /mnt/SDCARD/Apps/ on the SD card.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/app/rahub/__init__.py")
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/RAHub" "$ROOT/dist"
cp -r "$ROOT/app/." "$STAGE/RAHub/"
rm -rf "$STAGE/RAHub/data"
find "$STAGE" -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT/LICENSE" "$ROOT/THIRD_PARTY.md" "$STAGE/RAHub/"
chmod +x "$STAGE/RAHub/launch.sh"
OUT="$ROOT/dist/RAHub-v$VERSION.zip"
rm -f "$OUT"
(cd "$STAGE" && zip -qr -X "$OUT" RAHub)
echo "$OUT"
