#!/bin/bash
# Usage: SC_E5_STOCK_ROM=/private/factory.squashfs ./pack.sh E5_FLASH_TOOL Y5_FLASH_TOOL MC7510_FLASH_TOOL
set -euo pipefail
cd "$(dirname "$0")"
: "${SC_E5_STOCK_ROM:?Set SC_E5_STOCK_ROM to the private reference stock SquashFS for template generation}"
export CGO_ENABLED=0 GOPROXY=off
version=$(awk '$1=="const" && $2=="kitVersion"{gsub(/"/,"",$4);print $4}' installer.go)
test -n "$version"
out=dist/$version
test ! -e "$out"
umask 077
python3 -I - "$@" <<'PYTHON'
import os, subprocess, sys, tempfile
with tempfile.TemporaryDirectory(prefix="sc-local-test-") as fixtures:
    os.environ["SC_TEST_INPUTS"] = os.path.realpath(fixtures)
    subprocess.run([sys.executable, "-I", "compose.py", *sys.argv[1:]], check=True)
    for cmd in (["gofmt","-w","."], ["go","vet","./..."],
                ["go","test","-count=1","-timeout","150s","-trimpath","./..."]):
        subprocess.run(cmd, cwd="build/local", check=True)
PYTHON
mkdir -p "$out"
one() {
    local exe=superconsole-installer zipfile="$out/superconsole-installer-$version-$3.zip"
    if [ "$1" = windows ]; then exe=$exe.exe; fi
    echo "$3"
    mkdir -p "build/local/$3"
    (cd build/local && GOOS="$1" GOARCH="$2" go build -trimpath -buildvcs=false -ldflags='-s -w -buildid=' -o "$3/$exe" .)
    if [ "$1" = "$(go env GOOS)" ] && [ "$2" = "$(go env GOARCH)" ]; then
        "./build/local/$3/$exe" --verify
    fi
    zip -qjX -1 "$zipfile" "build/local/$3/$exe" START-HERE.txt build/local/guides/{E5-250MA,Y5-210MU,MC7510}.txt
    unzip -tq "$zipfile"
}
one darwin arm64 mac-apple-silicon
one darwin amd64 mac-intel
one windows amd64 windows
one linux amd64 linux-x86_64
one linux arm64 linux-arm64
(cd "$out" && shasum -a 256 *.zip > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
