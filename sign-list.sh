#!/bin/sh
# Signs docs/models.json after a change. The key stays out of the repo; UP_LIST_KEY says where it is.
set -eu
cd "$(dirname "$0")"
rm -f docs/models.json.sig
ssh-keygen -q -Y sign -f "${UP_LIST_KEY:-$HOME/.up-signing/list-key}" -n up-list docs/models.json
