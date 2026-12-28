#!/bin/sh
# Builds a new version of the MC7510 installer for Windows, macOS and Linux into dist/.
#
#   ./pack.sh --app RELEASE              a new SuperConsole app release (tar, sealed bundle or folder)
#   ./pack.sh --app RELEASE --stock TAR  and a new app for ZTE's side
#   ./pack.sh                            the same files, for a change to the installer itself
#
# --version X.Y.Z overrides the next version number. Commit release.json afterwards.
# Files that are not in inputs/ yet come from the programme's archive by their hash.
# MC7510_IDENTITY names the private list that identity.sh makes from the development modem.
set -eu
cd "$(dirname "$0")"
root=$(git rev-parse --show-toplevel)
mkdir -p inputs
archive() {
	python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from scbuild.core import Config; print(getattr(Config.load(), sys.argv[2]))' "$root/build-platform" "$1"
}
sed -n 's/^ *"sha256": "\([0-9a-f]\{64\}\)".*/\1/p' release.json | while read -r sum; do
	[ ! -f "inputs/$sum" ] || continue
	echo "Fetching $sum"
	ssh -n "$(archive nas_host)" "cat '$(archive nas_root)/cas/sha256/$(echo "$sum" | cut -c1-2)/$sum'" > "inputs/$sum.part"
	mv "inputs/$sum.part" "inputs/$sum"
done
exec go run ./cmd/pack --identity "${MC7510_IDENTITY:-$HOME/SuperConsole/control/mc7510-identity.txt}" "$@"
