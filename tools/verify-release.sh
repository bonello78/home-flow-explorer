#!/usr/bin/env bash
# Checks a published release of Home Flow Explorer.
#
# Home Assistant's Marketplace installs the integration from the source of the tag
# (there is no zip asset), so the release is trusted when:
#   1. the tag points at a commit that is on main (it was not moved to unreviewed code);
#   2. no file was attached to the release (nothing can be swapped in later);
#   3. the code at the tag passes both audits and the two card copies are identical.
set -euo pipefail
TAG="${1:?usage: verify-release.sh vX.Y.Z}"

git fetch --quiet --tags --force origin
git fetch --quiet origin main
COMMIT=$(git rev-list -n 1 "$TAG")
if ! git merge-base --is-ancestor "$COMMIT" origin/main; then
  echo "FAIL $TAG points at $COMMIT, which is not on main"; exit 1
fi
echo "ok   $TAG -> $COMMIT is on main"

ASSETS=$(gh release view "$TAG" --json assets -q '.assets | length')
if [ "$ASSETS" != "0" ]; then
  echo "FAIL $TAG has $ASSETS attached file(s); the integration is installed from the tag source only"; exit 1
fi
echo "ok   $TAG has no attached files"

WORK=$(mktemp -d)
git archive "$TAG" | tar -x -C "$WORK"
cd "$WORK"
cmp home-flow-explorer.js custom_components/home_flow_explorer/www/home-flow-explorer.js
echo "ok   card copies at $TAG are identical"
node tools/audit.mjs
python3 tools/audit.py
