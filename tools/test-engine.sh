#!/bin/sh
# Explicit release regression. For routine changes use go test on the affected packages.
set -eu
cd "$(dirname "$0")/../product/superconsole/radio/engine"
export GOPROXY=off GOTOOLCHAIN=local CGO_ENABLED=0
export GOFLAGS="${GOFLAGS:--mod=readonly}"
GOOS=linux GOARCH=arm64 go build -o /dev/null ./cmd/superconsole-radiod
GOOS=linux GOARCH=arm64 go vet ./...
go test "$@" ./...
# The desktop operator tool has separate inputs and is not installed on a router.
if [ "${SC_OPERATOR_TOOL:-0}" = 1 ]; then
    go build -tags operatortool ./...
    go test "$@" -tags operatortool ./drivers/y5 ./providers/t750
fi
