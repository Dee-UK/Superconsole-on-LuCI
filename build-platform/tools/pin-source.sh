#!/bin/bash
# Snapshot the committed product tree for the distribution builds, register it in the CAS and
# pin it in the build profiles. Usage: pin-source.sh OLD_ID  (the id the profiles pin now).
#
# The snapshot is the whole committed tree at HEAD (git archive), so new product directories
# are included automatically; there is no path list to maintain. Protections are unchanged:
# only committed blobs are archived, every commit has passed the publication and architecture
# checks before push, and private material never enters Git (it reaches builds only as
# private CAS inputs). Added: SOURCE_COMMIT, and the frozen kernel-input verifier sources each
# kernel lock names (ADR-0020), from their own commits.
set -euo pipefail
old=${1:?usage: pin-source.sh OLD_ID}
W=$(git rev-parse --show-toplevel); M=${SCBUILD_REPO:-$HOME/SuperConsole/superconsole}
cd "$W"
[ -z "$(git status --porcelain)" ] || { echo "pin-source: commit first (the snapshot is HEAD)" >&2; exit 1; }
C=$(git rev-parse HEAD); id=superconsole-distribution-${C:0:12}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
git archive --format=tar --prefix=src/ "$C" > "$T/main.tar"
mkdir -p "$T/src"; echo "$C" > "$T/src/SOURCE_COMMIT"
parts=("@$T/main.tar")
for vc in $(git ls-tree -r --name-only "$C" devices | grep 'kernel\.lock\.json$' | while read -r f; do
		git show "$C:$f" | python3 -c 'import json,sys; print(json.load(sys.stdin)["verifier-source-commit"])'; done | sort -u); do
	git archive --format=tar --prefix="src/kernel-verifier/$vc/" "$vc" -- platform/kernel/common > "$T/kv-$vc.tar"
	parts+=("@$T/kv-$vc.tar")
done
( cd "$T" && tar --uid 0 --gid 0 --uname '' --gname '' -cf "$T/extra.tar" src/SOURCE_COMMIT )
out=$(mktemp -d)/src-$id.tar
bsdtar --no-xattrs --no-mac-metadata -cf "$out" "${parts[@]}" "@$T/extra.tar"
( cd "$M" && SCBUILD_HOME=${SCBUILD_HOME:-$HOME/SuperConsole} ./scripts/scbuild cas add --file "$out" --id "$id" \
	--kind source --format tar --origin "git archive --prefix=src/ ${C:0:12} (whole tree; + SOURCE_COMMIT, kernel-verifier/<lock commits>)" \
	--desc "Common distribution source at ${C:0:12}" >&2 )
rm -rf "$(dirname "$out")"
python3 -I - "$id" "$M/build-platform/catalogue.json" "$W/build-platform/catalogue.json" <<'PY'
import json, sys
from pathlib import Path
i, a, b = sys.argv[1:]
e = [x for x in json.loads(Path(a).read_text())["entries"] if x["id"] == i]; assert len(e) == 1
d = json.loads(Path(b).read_text()); d["entries"] = sorted([x for x in d["entries"] if x["id"] != i] + e, key=lambda x: x["id"])
Path(b).write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")
PY
git grep -l "$old" -- '*.toml' | xargs sed -i '' "s/$old/$id/g"
python3 -I tools/check-architecture.py
git add -A; git commit -q -m "distribution: pin source ${C:0:12}${PIN_TRAILER:+

$PIN_TRAILER}"
echo "$id"
