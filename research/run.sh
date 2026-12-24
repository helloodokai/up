#!/bin/sh
# Looks for better models. It has no key, so all it can do is propose: a draft pull request with the evidence, brought
# up to date each time until it is approved with ./approve-list.sh.
set -eu
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain)" ] || { echo "Commit or put away your changes first."; exit 1; }
git fetch -q origin
back=$(git symbolic-ref -q --short HEAD || git rev-parse HEAD)
report=$(mktemp) UP=$(mktemp)
export UP
trap 'git checkout -qf "$back"; rm -f "$report" "$UP"' EXIT
git checkout -q --detach origin/main
"${VOWC:-vowc}" build main.vow --release -o "$UP"      # it does the picking
python3 tests/test_evidence.py
python3 tests/test_research.py
python3 research/propose.py "$report"
open=$(gh pr list --head list/next --state open --json number -q '.[0].number')
if git diff --quiet docs/models.json; then
  [ -z "$open" ] || gh pr close "$open" --comment "No longer better than the list there is." --delete-branch
  exit 0
fi
git checkout -q -B list/next
git rm -q --cached docs/models.json.sig && rm docs/models.json.sig
git commit -qam "feat(list): better models found on $(date -u +%F)"
git push -qf origin list/next
# Not `gh pr edit`: it asks for classic projects, which GitHub has retired, and fails.
if [ -n "$open" ]; then gh api -X PATCH "repos/{owner}/{repo}/pulls/$open" -F body=@"$report" --silent
else gh pr create --draft --head list/next --title "Better models found" --body-file "$report"; fi
