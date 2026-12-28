#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
base=devices/y5-210mu/flash-tool
git -C ../../.. archive HEAD "$base"/{ssh.go,input.go,go.mod,go.sum,internal/crypt,ssh_test.go} |
    tar -xf - --strip-components 3 -C build
sed -i '' 's|superconsole/y5-flash|superconsole/e5-flash|' build/go.mod
sed -i '' 's/slots + modem, string(app), string(root), string(boot)/modem, string(app), string(bundle)/' build/ssh_test.go
cp *.go modem.sh stock-a.sh build/
git -C ../../.. archive HEAD devices/e5-250ma/install/stock-return |
    tar -xf - --strip-components 4 -C build
src=${1:?path to E5-250MA-20261227-sysupgrade.bin}
echo "29477eb8f773f766bd3c6ba5970a44c0a4b3055be0642798d0d285357083f124  $src" | shasum -a 256 -c -
gzip -nc "$src" > build/firmware.gz
