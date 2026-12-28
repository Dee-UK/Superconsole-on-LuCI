# Y5-210MU eMMC. Shared by the stock installer and installed boot service.
fail() { echo "Stopped. $*" >&2; exit 1; }
hash() { sha256sum "$1" | cut -d' ' -f1; }
match() { [ "$(hash "$1")" = "$2" ] || fail "SHA-256 mismatch on $1"; }
part() {
    local node=mmcblk0p$1
    [ -b "/dev/$node" ] && grep -qx "PARTNAME=$2" "/sys/class/block/$node/uevent" &&
        [ "$(cat "/sys/class/block/$node/size")" = "$3" ] || fail "Expected $2 on $node ($3 sectors)"
    [ "$(grep -l -x "PARTNAME=$2" /sys/class/block/mmcblk0p*/uevent)" = "/sys/class/block/$node/uevent" ] ||
        fail "Ambiguous partition $2"
}
identify() {
    local word slot= root= dev
    set -f
    for word in $(cat /proc/cmdline); do
        case "$word" in
            bootslot=*) [ -z "$slot" ] || fail 'Duplicate slot'; slot=$word ;;
            root=*) [ -z "$root" ] || fail 'Duplicate root'; root=$word ;;
        esac
    done
    set +f
    case "$slot:$root" in
        bootslot=a:root=/dev/mmcblk0p28) active=a; other=b; live=28; boot=39; target=41 ;;
        bootslot=b:root=/dev/mmcblk0p41) active=b; other=a; live=41; boot=26; target=28 ;;
        *) fail 'Unknown or conflicting Y5 boot slot and root' ;;
    esac
    part 1 misc 1024
    part 26 boot_a 65536; part 27 rootfs_sig_a 1024; part 28 rootfs_a 131072
    part 39 boot_b 65536; part 40 rootfs_sig_b 1024; part 41 rootfs_b 131072
    dev=$(cat "/sys/class/block/mmcblk0p$live/dev")
    [ -n "$dev" ] && [ "$(awk '$5=="/rom" && $4=="/" && $0 ~ / - squashfs / {print $3}' /proc/self/mountinfo)" = "$dev" ] ||
        fail "Mounted /rom does not match slot $active"
    misc=/dev/mmcblk0p1
}
# Read the known 32-byte LK AB0 record. Never interpret other layouts.
record() {
    local hex
    hex=$(hexdump -v -s 2048 -n 32 -e '32/1 "%02x"' "$1") || fail 'Cannot read AB0'
    case "$hex" in
        00414230000000000[ef]??0[01]000[ef]??0[01]0000000000000000000000000000000000) ;;
        *) fail "Unknown Y5 slot record" ;;
    esac
    a=$(echo "$hex" | cut -c17-24); b=$(echo "$hex" | cut -c25-32)
    case "$active" in
        a) own=$a; peer=$b; at=2056; next=2060 ;;
        b) own=$b; peer=$a; at=2060; next=2056 ;;
    esac
    case "$own:$peer" in 0f????00:0e????00) ;; *) fail "Running slot is not preferred" ;; esac
}
# Only sector four can be written. Compare the entire partition on both sides.
snapshot() {
    cat "$misc" > before
    [ "$(wc -c < before)" -eq 524288 ] || fail 'Short misc read'
    record before
    cp before expected
}
patch() { printf "$2" | dd of=expected bs=1 seek="$1" conv=notrunc 2>/dev/null; }
commit_record() {
    local old new
    old=$(hash before); new=$(hash expected)
    [ "${#old}" = 64 ] && [ "${#new}" = 64 ] || fail 'Missing selector hash'
    match "$misc" "$old"
    [ "$old" != "$new" ] || return 0
    dd if=expected of="$misc" bs=512 skip=4 seek=4 count=1 conv=notrunc
    sync
    match "$misc" "$new"
}
