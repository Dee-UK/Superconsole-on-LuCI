#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
inputs=${1:?directory with pinned inputs}
export LIMA_HOME=$HOME/SuperConsole/lima
vm() { limactl shell --workdir /tmp scbuild "$@"; }
mkdir -p build payload
vm_dir=$(vm mktemp -d /build/scratch/y5-ssh.XXXXXXXX)
[[ "$vm_dir" = /build/scratch/y5-ssh.???????? ]]
echo "$vm_dir" > build/vm
COPYFILE_DISABLE=1 tar --no-xattrs -cf - firmware inputs.sha256 -C "$inputs" base.squashfs board.conf check kernel apks keys |
    vm bash -c "set -e; cd '$vm_dir'; tar -xf -; sudo bash firmware/compose.sh"
vm sudo cat "$vm_dir/root.img.gz" > build/root.img.gz
gzip -t build/root.img.gz
echo "New candidate in build/root.img.gz. Keep the released payload intact."
