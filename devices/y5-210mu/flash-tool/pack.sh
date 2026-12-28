#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export CGO_ENABLED=0 GOPROXY=off
version=$(awk '$1=="version" {gsub(/"/,"",$3);print $3}' release.go)
test -n "$version"
out=dist/$version
mkdir -p "$out" build
python3 -I audit.py
go test -timeout 60s -trimpath ./...
go run -trimpath . --verify
build_one() {
    local name=y5-installer
    if [ "$1" = windows ]; then name=$name.exe; fi
    echo "$3"
    GOOS="$1" GOARCH="$2" go build -buildvcs=false -trimpath -ldflags='-s -w -buildid=' -o "build/$name" .
    target="$out/y5-installer-$version-$3.zip"
    test ! -f "$target"
    zip -qjX "$target" "build/$name" OWNER-README.txt
}
build_one darwin arm64 mac-apple-silicon
build_one darwin amd64 mac-intel
build_one windows amd64 windows
build_one linux amd64 linux-x86_64
build_one linux arm64 linux-arm64
(cd "$out" && shasum -a 256 *.zip > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
