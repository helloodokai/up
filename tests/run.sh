#!/bin/sh
# Every test: the examples in the .vow files, then the service tests, four at a time.
set -eu
cd "$(dirname "$0")/.."
export VOWC="${VOWC:-vowc}"
one() {
  log="${TMPDIR:-/tmp}/up-$1.log"
  if python3 tests/service.py "Service.$1" >"$log" 2>&1; then echo "ok   $1"; else echo "FAIL $1"; cat "$log"; return 1; fi
}
if [ "${1:-}" = one ]; then one "$2"; exit; fi
python3 tests/test_research.py
"$VOWC" test main.vow | grep -v '^PASS' || true
"$VOWC" test main.vow --quick >/dev/null
window/up/build-menubar.sh
LIBRARY_PATH="$PWD/dist" "$VOWC" test window/up/face.vow --quick >/dev/null
grep -o 'def test_[a-z_]*' tests/service.py | cut -c5- |
  xargs -P 4 -n 1 tests/run.sh one
