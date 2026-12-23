#!/bin/sh
# Builds dist/up (the service) and dist/Up.app (its window, with the service inside).
set -eu
cd "$(dirname "$0")"
VOWC="${VOWC:-vowc}"
mkdir -p dist
"$VOWC" build main.vow --release -o dist/up
cp kit/up.js window/up/ui/up.js
cp kit/up.js docs/up.js
rm -rf dist/Up.app
"$VOWC" build window/up/main.vow --app --release -o dist/Up.app
cp dist/up dist/Up.app/Contents/Resources/up
codesign --force --deep --sign - dist/Up.app
