#!/bin/sh
# Signs docs/models.json after a change; --check only says whether it is signed by the key that `up` trusts.
# The key stays out of the repo; UP_LIST_KEY says where it is.
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" != --check ]; then
  rm -f docs/models.json.sig
  ssh-keygen -q -Y sign -f "${UP_LIST_KEY:-$HOME/.up-signing/list-key}" -n up-list docs/models.json
fi
signers=$(mktemp)
trap 'rm -f "$signers"' EXIT
sed -n 's/.*return "\(ssh-ed25519 [^"]*\)".*/up \1/p' trust.vow >"$signers"
ssh-keygen -Y verify -f "$signers" -I up -n up-list -s docs/models.json.sig <docs/models.json
