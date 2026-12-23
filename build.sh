#!/bin/sh
# Builds dist/up (the service) and dist/Up.app (its window, with the service inside).
set -eu
cd "$(dirname "$0")"
VOWC="${VOWC:-vowc}"
mkdir -p dist
"$VOWC" build main.vow --release -o dist/up
cp kit/up.js window/up/ui/up.js
cp kit/up.js docs/up.js
cp icon.png window/up/icon.png
rm -rf dist/Up.app
window/up/build-menubar.sh
LIBRARY_PATH="$PWD/dist" MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-26.0}" "$VOWC" build window/up/main.vow --app --release -o dist/Up.app
cp dist/up dist/Up.app/Contents/Resources/up
plutil -replace LSUIElement -bool true dist/Up.app/Contents/Info.plist   # no Dock icon, not even for a moment
plutil -replace CFBundleIdentifier -string ai.odok.up dist/Up.app/Contents/Info.plist
codesign --force --deep --sign - dist/Up.app
