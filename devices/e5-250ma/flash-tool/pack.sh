#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export CGO_ENABLED=0 GOPROXY=off
version=$(awk '$1=="version" {gsub(/"/,"",$3);print $3}' release.go)
test -n "$version"
out=dist/$version
test ! -e "$out"
./prepare.sh "$1"
(cd build && go vet . ./internal/crypt && go test -count=1 -timeout 60s -trimpath . ./internal/crypt && go run -trimpath . --verify)
mkdir -p "$out"
build_one() {
    local name=e5-installer
    if [ "$1" = windows ]; then name=$name.exe; fi
    echo "$3"
    mkdir -p "build/$3"
    (cd build && GOOS="$1" GOARCH="$2" go build -buildvcs=false -trimpath -ldflags='-s -w -buildid=' -o "$3/$name" .)
    zip -qjX "$out/e5-installer-$version-$3.zip" "build/$3/$name" OWNER-README.txt
}
build_one darwin arm64 mac-apple-silicon
build_one darwin amd64 mac-intel
build_one windows amd64 windows
build_one linux amd64 linux-x86_64
build_one linux arm64 linux-arm64
(cd "$out" && shasum -a 256 *.zip > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
