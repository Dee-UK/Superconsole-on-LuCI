# Runs after firmware/slots.sh. All inputs except the detected slot come
# from the embedded release or from the authenticated session's first read.
stock_boot=7ec13fcec67b37dfcab1893f544be629bea2d7064e65be02a8dfd47944aa9fc7
stock_rom=6a7945dcd695a5247f696aa6e0a038c624ab39ba8e9df00a722c4dabb98a390a
bank=b59fc0b924c7152b3590e2c3cf7d01940be902ffed743fc865f41635734c8361
sig=aefeb02634a23ef6ae09edd32805308f51105e30cc25305867471a0a177a2f47
sdk=273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9

prefix() {
    local sum
    sum=$(head -c "$2" "/dev/mmcblk0p$1" | sha256sum)
    [ "${sum%% *}" = "$3" ] || fail "Unknown read-only firmware on p$1"
}
stock() {
    match "/dev/mmcblk0p$1" "$stock_boot"
    prefix "$2" 45983482 "$stock_rom"
}
openwrt() {
    match "/dev/mmcblk0p$1" "$ow_boot"
    prefix "$2" "$ow_size" "$ow_rom"
}
idle() {
    local n holder file backing id
    for n in "$target" "$boot"; do
        id=$(cat "/sys/class/block/mmcblk0p$n/dev")
        [ -n "$id" ] || fail 'Device number unavailable'
        if awk -v id="$id" '$3==id {found=1} END {exit !found}' /proc/self/mountinfo; then
            fail "p$n is mounted"
        fi
        [ "$(cat "/sys/class/block/mmcblk0p$n/ro")" = 0 ] || fail "p$n is read-only"
        for holder in /sys/class/block/mmcblk0p"$n"/holders/*; do
            [ ! -e "$holder" ] || fail "p$n has a block-device holder"
        done
    done
    for file in /sys/block/loop*/loop/backing_file; do
        [ -f "$file" ] || continue
        backing=$(cat "$file")
        case "$backing" in *mmcblk0p"$target"|*mmcblk0p"$boot"|*rootfs_"$other"|*boot_"$other") fail 'Dormant slot is in use' ;; esac
    done
    if pidof sysupgrade opkg apk fwupdate >/dev/null; then fail 'Updater busy'; fi
}
app_present() {
    opkg status luci-app-superconsole 2>/dev/null | grep -q '^Status: .* installed$'
}
verify_app() {
    match /usr/share/superconsole/FILES.sha256 "$app_manifest"
    (cd / && sha256sum -c /usr/share/superconsole/FILES.sha256 >/dev/null) || fail 'Stock app files differ'
}
space() {
    local space
    space=$(df -k "$1" | awk 'END{print $(NF-2)}')
    [ "$space" -ge "$2" ] || fail "Need $2 KiB free on $1"
}
check_stock() {
    [ "$(uname -r)" = 5.15.150 ] && grep -qx "DISTRIB_RELEASE='23.05.3'" /etc/openwrt_release ||
        fail 'Requires Y5 stock OpenWrt 23.05.3 with kernel 5.15.150'
    for tool in gunzip opkg df chmod mv; do
        command -v "$tool" >/dev/null || fail "Missing $tool"
    done
    stock "$running_boot" "$live"
    match /usr/lib/libqlril.so "$sdk"
    opkg print-architecture | grep -q ' aarch64_cortex-a55_neon-vfpv4 ' || fail 'Unsupported stock package architecture'
    [ -x /etc/init.d/rpcd ] && [ -d /www/luci-static ] || fail 'Stock LuCI is required'
    [ ! -L /etc/superconsole ] && [ ! -L /data/superconsole-radio ] || fail 'Unexpected app symlink'
    if app_present; then
        verify_app
        echo 'Stock app already installed and verified.'
    else
        [ ! -e /etc/superconsole/radio-capability ] && [ ! -e /usr/share/superconsole/FILES.sha256 ] ||
            fail 'Earlier unmanaged SuperConsole files present'
        space /overlay 11264
    fi
    [ "$action" != check ] || space /tmp 32768
}
review() {
    [ "$(id -u)" = 0 ] && [ "$(uname -m)" = aarch64 ] || fail 'Sign in as root on a Y5-210MU'
    for tool in awk cat cp cut dd grep head hexdump mkdir mktemp pidof rm rmdir sha256sum sync reboot; do
        command -v "$tool" >/dev/null || fail "Missing $tool"
    done
    identify
    record "$misc"
    case "$own" in 0f0[0-4]0100) ;; *) fail 'Running slot is unconfirmed or its boot counter is too high' ;; esac
    case "$active" in a) running_boot=26 ;; b) running_boot=39 ;; esac
    part 4 nvcfg 65536; part 5 nvdata 65536; part 6 protect1 16384; part 7 protect2 16384
    part 8 mcf1_a 16384; part 9 mcf2_a 16384; part 10 mcf1_b 16384; part 11 mcf2_b 16384
    part 47 user_data 5883776
    for n in 1 26 28 39 41; do
        case "$n" in 1) start=64 ;; 26) start=549952 ;; 28) start=616512 ;; 39) start=948288 ;; 41) start=1014848 ;; esac
        [ "$(cat "/sys/class/block/mmcblk0p$n/start")" = "$start" ] || fail "Unexpected p$n offset"
    done
    match /dev/mmcblk0boot0 "$bank"; match /dev/mmcblk0boot1 "$bank"
    match /dev/mmcblk0p27 "$sig"; match /dev/mmcblk0p40 "$sig"
    idle
    if [ "$mode" = switch ]; then
        case "$peer" in 0e0[0-4]0100) ;; *) fail 'Other slot is not confirmed or counter is high' ;; esac
        if [ "$(uname -r)" = 6.18.44-sc-mt6890.1 ]; then
            openwrt "$running_boot" "$live"; stock "$boot" "$target"
            [ "$(cat /var/run/y5-confirmed)" = "$active" ] || fail 'Wait for boot confirmation'
        else
            stock "$running_boot" "$live"; openwrt "$boot" "$target"
        fi
    else
        check_stock
    fi
    state=$(hash "$misc")
    [ "${#state}" = 64 ] || fail 'Cannot hash misc'
}
write_image() {
    local node=/dev/mmcblk0p$1
    idle
    match "$misc" "$locked"
    echo "Writing and reading back $node"
    gunzip -c "$2" | dd of="$node" bs=65536 conv=notrunc
    sync
    match "$node" "$3"
}
install_app() {
    if ! app_present; then
        echo 'Installing SuperConsole in the stock overlay'
        opkg install "$PWD/app.ipk"
        app_present || fail 'Stock package did not install'
    fi
    verify_app
    sh capability
    [ -s /etc/superconsole/radio-capability ] || fail 'Stock radio setup failed'
    sync
}

review
if [ "$action" = check ]; then
    echo "READY $active $state"
    exit 0
fi
[ "$active:$state" = "$expected_slot:$expected_state" ] || fail 'Boot state changed, start again'
mkdir /tmp/y5-install.lock || fail 'Another installation is running'
trap 'rmdir /tmp/y5-install.lock' EXIT
snapshot
match before "$expected_state"
if [ "$mode" = install ]; then
    match app.ipk "$app_hash"
    match capability "$cap_hash"
    match boot.gz "$boot_gz"
    match root.gz "$root_gz"
    [ "$(gunzip -c root.gz | sha256sum | cut -d' ' -f1)" = "$ow_root" ] &&
        [ "$(gunzip -c boot.gz | sha256sum | cut -d' ' -f1)" = "$ow_boot" ] || fail 'Damaged transfer'
    if ! app_present; then opkg --noaction install "$PWD/app.ipk"; fi

    # Exhaust the dormant slot before replacing either image. An interrupted
    # transfer leaves the working stock system as the only eligible choice.
    patch "$((next+1))" '\006\000'
    commit_record
    locked=$(hash expected)
    write_image "$target" root.gz "$ow_root"
    write_image "$boot" boot.gz "$ow_boot"
    install_app
    match "$misc" "$locked"
    snapshot
    match before "$locked"
    patch "$((next+1))" '\005\000'
fi
idle
patch "$at" '\016'
patch "$next" '\017'
commit_record
echo "SELECTED $other $(hash expected)"
