#!/bin/bash
# Build from Git objects, preserving the heritage checkout and the existing SSH service.
set -euo pipefail
cd "$(dirname "$0")"
source_repo=${1:?path to the heritage Git repository}
commit=789c97886da8afbf51840a38fa3de5ae4f2de20e
mkdir -p build
dir=$(mktemp -d "$PWD/build/legacy.XXXXXXXX")
git -C "$source_repo" archive "$commit" scripts/build-release.py packages/luci-app-superconsole \
    device/radio device/native-session device/cutover-run.c lib \
    ':(exclude)packages/luci-app-superconsole/root/etc/init.d/y5-ssh' | tar -xf - -C "$dir"
python3 "$dir/scripts/build-release.py" --version 0.3.17-3 --output outputs/app.ipk
echo "4ce4961a6feb47c29e2e4122b5a2880c7255fc1506eb6517f2052aa3918cb2ff  $dir/outputs/app.ipk" | shasum -a 256 -c -
