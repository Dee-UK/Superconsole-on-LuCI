#!/bin/sh
# Contract suite: schema fixtures, then simulator and v2-converted provider output.
# Offline: Go uses only the local module cache.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
python3 -I "$root/product/superconsole/api/tests/run.py"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
( cd "$root/product/superconsole/radio/engine" && GOPROXY=off GOFLAGS="${GOFLAGS:--mod=readonly}" GOTOOLCHAIN=local CGO_ENABLED=0 \
    go run ./cmd/sc-contract-dump "$out" "$root/product/superconsole/radio/contract/examples" )
( cd "$root/product/superconsole/radio/engine" && SC_T830_CONTRACT_OUT="$out" GOPROXY=off GOFLAGS="${GOFLAGS:--mod=readonly}" GOTOOLCHAIN=local CGO_ENABLED=0 \
    go test ./providers/t830 )
python3 -I "$root/product/superconsole/api/tests/run.py" --provider-dir "$out"
