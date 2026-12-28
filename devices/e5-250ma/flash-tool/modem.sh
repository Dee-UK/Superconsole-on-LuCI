# Sent over a single authenticated SSH transport. All platform operations are E5-specific.
PATH=/usr/sbin:/usr/bin:/sbin:/bin
set -f
stock=011325951a437fd40b68d383d43f57256f4a4645c3a14dde74e27ba11d19d5eb
rom=2b9318a789a078dc77c1a441fc2f03be5e366d00a5cac01c7f3160a77e256b4b
slots=/usr/libexec/boot-fallback/slots
fail() { echo "E5 stopped: $*" >&2; exit 1; }
match() { [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ] || fail "unexpected contents of $1"; }
attr() { [ "$(cat "$1")" = "$2" ] || fail "unexpected $1"; }
part() {
    p=/sys/class/mtd/mtd$1
    attr "$p/name" "$2"
    attr "$p/size" "$3"
    attr "$p/writesize" 4096
    attr "$p/erasesize" 262144
    attr "$p/bad_blocks" 0
    if [ -f "$p/offset" ]; then attr "$p/offset" "$(($4))"; fi
}
records() {
    case "$1" in
    b) rec=00414230ffffffff0e0001000f000100 ;;
    a) rec=00414230ffffffff0f0001000e000100 ;;
    *) fail 'unknown slot' ;;
    esac
    for offset in 2048 264192 526336 788480; do
        value=$(hexdump -v -s "$offset" -n 16 -e '16/1 "%02x"' /dev/mtd3ro)
        [ "$value" = "$rec" ] || fail "boot records unsettled or inconsistent at $offset"
    done
}
stock_rom() {
    [ "$(head -c 34835458 "$1" | sha256sum | cut -d' ' -f1)" = 180b043553c698e78269531981e94040cd33b1e5c2e755b91f3c407797406638 ] || fail 'unrecognised E5 stock ROM'
}
identify() {
    [ "$(id -u)" = 0 ] || fail 'requires existing root SSH'
    active=; ubi=
    for word in $(cat /proc/cmdline); do
        case "$word" in
        bootslot=*) [ -z "$active" ] || fail 'ambiguous slot'; active=${word#*=} ;;
        ubi.mtd=*) [ -z "$ubi" ] || fail 'ambiguous UBI'; ubi=${word#*=} ;;
        esac
    done
    kernel=$(uname -r)
    case "$active:$kernel" in
    b:5.4.238) target=a; [ "$ubi" = 42 ] || fail 'stock B must use MTD42' ;;
    a:5.4.238) target=b; [ "$ubi" = 29 ] || fail 'stock A must use MTD29' ;;
    a:6.18.44-sc-mt6890.5) target=b ;;
    *) fail 'expected E5-250MA stock B or the matching OpenWrt A' ;;
    esac
    part 3 misc 1048576 0x700000
    part 27 boot_a 33554432 0x11500000
    part 29 rootfs_a 67108864 0x13600000
    part 40 boot_b 33554432 0x1db00000
    part 42 rootfs_b 67108864 0x1fc00000
    attr /sys/class/ubi/ubi0_0/name rootfs
    match /dev/mtd40ro "$stock"
    if [ "$kernel" != 5.4.238 ]; then
        attr /sys/class/ubi/ubi0/mtd_num 29
        match /sys/kernel/notes 88c850cbcbfcf478551e42786687ec409efe47fce69642f3b775d0fdba33ff67
        match /dev/mtd27ro "$product"
        match /dev/ubi0_0 "$rom"
        grep -q '"state":"acknowledged"' /var/run/boot-success.json || fail 'A has not acknowledged this boot'
        [ "$mode" = switch ] || [ "$mode" = status ] || fail 'already running OpenWrt A'
    else
        attr /sys/class/ubi/ubi0/mtd_num "$ubi"
        attr /sys/class/ubi/ubi0_1/name rootfs_data
        grep -Eq '^(/dev/root|/dev/ubiblock0_0) /rom squashfs ro[, ]' /proc/mounts || fail 'expected stock SquashFS'
        grep -Eq '^(ubi0:rootfs_data|/dev/ubi0_1|ubi0_1) /overlay ubifs rw[, ]' /proc/mounts || fail 'persistent stock overlay required'
        stock_rom /dev/ubi0_0
        match /sbin/quec_bootctrl 0c4a430f2473e16e24aad08826afd8aeed376355085de1f12bfe5c52e1ae2065
        match /lib/upgrade/bootctrl.sh 6ca6be4d2b964fbf11b85f9b9ab4a64f89cb2d48b438110663fe768e8374b567
    fi
}
idle() {
    set +f
    for d in /sys/class/ubi/ubi*; do
        [ -e "$d/mtd_num" ] || continue
        [ "$(cat "$d/mtd_num")" != "${1:-29}" ] || fail "rootfs ${2:-a} attached"
    done
    set -f
    [ ! -e /sys/class/ubi/ubi3 ] || fail 'UBI 3 occupied'
    case "${1:-29}" in 29) busy='27|29';; 42) busy='40|42';; esac
    if grep -Eq "mtd(block)?($busy) " /proc/mounts || pidof sysupgrade ubiformat mtd zmtk_boot_done >/dev/null; then fail 'target busy'; fi
    records "${3:-b}"
}
app_ok() {
    match /usr/share/superconsole/FILES.sha256 "$manifest"
    (cd / && sha256sum -c usr/share/superconsole/FILES.sha256 >/dev/null) || fail 'legacy files differ'
    grep -qx 'abi=e5-qlril-c751236f' /etc/superconsole/radio-capability || fail 'E5 radio profile missing'
}
space() { [ "$(df -k "$1" | awk 'END{print $(NF-2)}')" -ge "$2" ] || fail "insufficient space in $1"; }
admit() {
    idle
    match /dev/mtd27ro "$stock"
    for tool in ubiformat ubiattach ubidetach mtd opkg uci curl openssl jsonfilter uhttpd mount umount mktemp pidof gzip cmp; do
        command -v "$tool" >/dev/null || fail "missing $tool"
    done
    [ -w /dev/mtd29 ] && [ -w /dev/mtd27 ] && [ -w /dev/ubi_ctrl ] || fail 'NAND unavailable'
    [ -x /www/cgi-bin/luci ] && [ -f /usr/lib/uhttpd_ubus.so ] && [ -x /etc/init.d/memohi ] || fail 'stock web stack missing'
    [ -s /etc/web/conf/server.crt ] && [ -s /etc/web/conf/server.key ] || fail 'stock TLS missing'
    [ ! -e /etc/openwrt-return ] && [ ! -e /etc/init.d/openwrt-return ] || fail 'existing return adapter'
    match /etc/web/conf/app.conf e4bf545245f6b8ee9fdb0a39aa80e8ec9906adfc1a12f7a326f40cbb773bf139
    match /etc/web/views/index.html 020785d63679cee005bd79ce85d072dddea38223cc097d13d2b01f38349bb2f2
    (set +u; . /lib/functions/network.sh
     network_get_device dev lan && [ "$dev" = br-lan ] && network_get_ipaddr ip lan &&
     [ "$ip" = "$(uci -q get network.lan.ipaddr)" ]) || fail 'expected static br-lan'
    opkg print-architecture | grep -q ' aarch64_cortex-a55_neon-vfpv4 ' || fail 'unsupported stock package architecture'
    for d in /etc/superconsole /data/superconsole-radio /usr/lib/e5-radio; do [ ! -L "$d" ] || fail "unexpected symlink $d"; done
    if opkg status luci-app-superconsole | grep -q '^Status: .* installed$'; then
        app_ok; installed=yes; space /overlay 1024
    else
        [ ! -e /etc/superconsole/radio-capability ] && [ ! -e /usr/lib/e5-radio ] && [ ! -e /usr/share/superconsole ] || fail 'existing SuperConsole files'
        installed=no; space /overlay 10240
    fi
    if [ "$action" = check ]; then space /tmp 65536; else space /tmp 12288; fi
}
cleanup() {
    if [ "$mounted" = yes ]; then umount "$mnt" || return; fi
    if [ "$attached" = yes ]; then ubidetach -d 3 >/dev/null || return; fi
    rmdir /tmp/e5-install.lock
}
install_a() {
    verify_uploads
    if [ "$installed" = no ]; then
        opkg --noaction install "$PWD/app.ipk"
        opkg install "$PWD/app.ipk"
    fi
    app_ok
    echo 'Legacy E5 SuperConsole package verified on B'
    idle
    ubiformat /dev/mtd29 -y -q -f rootfs_a.ubi
    ubiattach /dev/ubi_ctrl -m 29 -d 3 >/dev/null
    attached=yes
    attr /sys/class/ubi/ubi3/mtd_num 29
    attr /sys/class/ubi/ubi3/total_eraseblocks 256
    attr /sys/class/ubi/ubi3_0/name rootfs
    attr /sys/class/ubi/ubi3_0/type static
    attr /sys/class/ubi/ubi3_0/data_bytes 12394496
    attr /sys/class/ubi/ubi3_1/name rootfs_data
    attr /sys/class/ubi/ubi3_1/type dynamic
    [ $(( $(cat /sys/class/ubi/ubi3/reserved_for_bad) + $(cat /sys/class/ubi/ubi3/avail_eraseblocks) )) = 80 ] || fail 'UBI reserve'
    match /dev/ubi3_0 "$rom"
    # Same restore location as OpenWrt nand_restore_config. Never mount the live overlay here.
    mnt=$PWD/data
    mkdir "$mnt"
    mount -t ubifs /dev/ubi3_1 "$mnt"
    mounted=yes
    cp sysupgrade.tgz "$mnt/sysupgrade.tgz"
    sync
    umount "$mnt"
    mounted=no
    mount -r -t ubifs /dev/ubi3_1 "$mnt"
    mounted=yes
    cmp sysupgrade.tgz "$mnt/sysupgrade.tgz" || fail 'settings readback'
    umount "$mnt"
    mounted=no
    rmdir "$mnt"
    ubidetach -d 3 >/dev/null
    attached=no
    echo 'OpenWrt root and first-boot settings verified'
    idle
    mtd -q write boot_a.img boot_a
    sync
    match /dev/mtd27ro "$product"
    echo 'Signed A boot image verified'
    sh install.sh
    app_ok
    sync
}
main() {
    identify
    if [ "$action" = restart ]; then
        [ "$target" = "$expected" ] || fail 'active slot changed'
        records "$target"
        sync
        echo RESTART
        reboot
        exit
    fi
    records "$active"
    if [ "$active:$kernel" = a:5.4.238 ] && [ "$mode" != status ]; then
        stock_a
        fail 'unexpected return from B preparation'
    fi
    case "$mode" in
    status)
        echo "E5 running $active ($kernel), selected $active, four confirmed records, zero retries"
        if [ "$kernel" != 5.4.238 ]; then "$slots" status; cat /var/run/boot-success.json; fi
        exit 0 ;;
    app) app_ok; echo 'Verified stock B radio app'; exit 0 ;;
    install) admit ;;
    switch)
        if [ "$active" = b ]; then
            match /dev/mtd27ro "$product"
            sha256sum -c /etc/openwrt-return/approved.sha256 >/dev/null
        else
            "$slots" status | grep -q '"next":"a"' || fail 'unexpected selector'
        fi ;;
    *) fail 'unknown operation' ;;
    esac
    if [ "$action" = check ]; then echo "READY $active"; exit 0; fi
    [ "$action" = apply ] && [ "$target" = "$expected" ] || fail 'unexpected direction'
    mkdir /tmp/e5-install.lock || fail 'another transaction or previous interruption'
    attached=no mounted=no
    trap cleanup EXIT
    if [ "$mode" = install ]; then install_a; fi
    match /dev/mtd40ro "$stock"
    match /dev/mtd27ro "$product"
    records "$active"
    if [ "$target" = a ]; then
        sha256sum -c /etc/openwrt-return/approved.sha256 >/dev/null
        /sbin/quec_bootctrl -F
    else
        "$slots" next b
    fi
    sync
    records "$target"
    echo "SELECTED $target"
}
main
