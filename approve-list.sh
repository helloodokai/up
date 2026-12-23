#!/bin/sh
# Shows the list the daily research proposes. On a yes: signs it and merges it, and every `up` can see it.
set -eu
cd "$(dirname "$0")"
[ -z "$(git status --porcelain)" ] || { echo "Commit or put away your changes first."; exit 1; }
git fetch -q origin
gh pr view list/next --json state,body -q 'select(.state == "OPEN") | .body' | grep . || { echo "Nothing to approve."; exit 0; }
git checkout -q -B list/next origin/list/next
trap 'git checkout -q main' EXIT
others=$(git diff --name-only origin/main...list/next | grep -v '^docs/models.json\(.sig\)\{0,1\}$' || true)
[ -z "$others" ] || { echo "This changes more than the list, so it was left alone: $others"; exit 1; }
python3 research/check.py docs/models.json
printf 'Sign and publish this list? [y/N] '
read -r answer
[ "$answer" = y ] || { echo "Left as it was."; exit 0; }
./sign-list.sh
git add docs && git commit -qm "chore(list): sign" && git push -q origin list/next
gh pr ready list/next
gh pr merge list/next --squash --delete-branch
git checkout -q main && git pull -q
