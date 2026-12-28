#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export LIMA_HOME=$HOME/SuperConsole/lima
COPYFILE_DISABLE=1 tar --no-xattrs -cf - rehearse.py release.go modem.sh firmware build/sample.gz payload/{app.ipk,boot.img.gz} -C "$1" kernel.notes |
    limactl shell --workdir /tmp scbuild bash -c 'set -e; cd "$(mktemp -d /build/scratch/y5-rehearse.XXXXXXXX)"; pwd; tar -xf -; sudo python3 -B rehearse.py'
