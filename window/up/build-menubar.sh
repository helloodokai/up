#!/bin/sh
# Builds dist/libupmenubar.a from menubar.m. Building or testing window/up needs LIBRARY_PATH set to dist.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p dist
clang -c -O2 -fobjc-arc -mmacosx-version-min="${MACOSX_DEPLOYMENT_TARGET:-26.0}" window/up/menubar.m -o dist/menubar.o
ar -rcs dist/libupmenubar.a dist/menubar.o
