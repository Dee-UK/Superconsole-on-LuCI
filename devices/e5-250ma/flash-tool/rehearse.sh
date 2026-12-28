#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export LIMA_HOME=$HOME/SuperConsole/lima GOPROXY=off CGO_ENABLED=0
stock=${1:?stock rootfs volume}
boot=${2:?stock boot_b}
root=${3:?candidate SquashFS}
echo "28245c8f95b82fb1b3bbf99626f013cf86ddabc854d28c0d64d1448e42cac969  $stock
011325951a437fd40b68d383d43f57256f4a4645c3a14dde74e27ba11d19d5eb  $boot
0483919be1167a3a0b6d4313769d900d9a781b220a0bf354d0a606f4222ef907  $root" | shasum -a 256 -c -
mkdir -p build/fixture
(cd build && E5_REHEARSE=1 go test -count=1 -run TestSettings .)
# Omit stock credentials, configuration and identity material from the VM inputs.
if [ ! -d build/stockroot ]; then
    unsquashfs -no-xattrs -no-progress -d build/stockroot "$stock" bin/busybox bin/opkg usr/bin usr/sbin/dropbear etc/config/dropbear usr/sbin/uhttpd 'usr/lib/*.so*' usr/lib/opkg usr/lib/lua sbin/quec_bootctrl sbin/ubusd sbin/uci 'lib/*.so*' lib/upgrade/bootctrl.sh \
      www/cgi-bin/luci etc/opkg.conf etc/opkg etc/web/conf/app.conf etc/web/views/index.html etc/group
fi
if ! cmp -s "$boot" build/boot.stock; then cp "$boot" build/boot.stock; fi
if ! cmp -s "$root" build/rom.squashfs; then cp "$root" build/rom.squashfs; fi
COPYFILE_DISABLE=1 tar --no-xattrs -cf - rehearse.py -C build fixture stockroot boot.stock rom.squashfs |
    limactl shell --workdir /tmp scbuild bash -c 'set -e; umask 077; cd "$(mktemp -d /build/scratch/e5-rehearse.XXXXXXXX)"; pwd; tar -xf -; sudo python3 -B rehearse.py'
