# ER701 prototype. Only read metadata, the stock boot digest and BCAB header.
set -eu
stop() { echo "ER701 inventory stopped. $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || stop 'Root SSH required.'
[ -r /proc/device-tree/compatible ] || stop 'Missing device tree.'
dt=$(tr '\000' '\n' </proc/device-tree/compatible)
if printf '%s\n' "$dt" | grep -qx 'tplink,er701-5g-outdoor'; then
    board=TP-Link
elif printf '%s\n' "$dt" | grep -qx 'mediatek,evb6990_cpe_mt7990_emmc'; then
    board=MediaTek
else
    stop 'Unsupported board identity.'
fi

# eMMC numbering can change. Resolve labels once, require a single parent.
disk=
part() {
    hits=$(grep -lx "PARTNAME=$1" /sys/class/block/mmcblk*p*/uevent 2>/dev/null || :)
    [ -n "$hits" ] && [ -f "$hits" ] || stop "Missing or ambiguous $1."
    d=${hits%/uevent}
    node=${d##*/}
    [ -n "$disk" ] || disk=${node%p*}
    [ "${node%p*}" = "$disk" ] || stop 'Labels span different disks.'
    [ "$(cat "$d/size")" = "$2" ] || stop "Unexpected size of $1."
    [ -b "/dev/$node" ] || stop "Missing block device for $1."
}
part misc 1024
misc=/dev/$node
part boot_a 65536
stock=/dev/$node
part boot_b 65536
part rootfs_a 524288
a=$node
part rootfs_b 524288
b=$node
part wlan_a 10240
part wlan_b 10240
part tp_data 2048
part lte-config 40960
part user-config 20480
part database 102400

stock_match=no
if [ "$(sha256sum "$stock" | cut -d' ' -f1)" = db80a63359b9292c79f58b87f3b3acb2137b5d008c993df7bf0e25c51a57d127 ]; then
    stock_match=yes
fi
[ "$board" = TP-Link ] || [ "$stock_match" = yes ] || stop 'Generic MT6990 board without the verified ER701 stock boot image.'
set -f
slot= root=
for arg in $(cat /proc/cmdline); do
    case "$arg" in
        bootslot=*) [ -z "$slot" ] || stop 'Duplicate boot slot.'; slot=$arg ;;
        root=*) [ -z "$root" ] || stop 'Duplicate root.'; root=$arg ;;
    esac
done
case "$slot" in
    bootslot=a) live=a; expected=$a ;;
    bootslot=b) live=b; expected=$b ;;
    *) stop 'Unknown running slot.' ;;
esac
case "$root" in
    "root=/dev/$expected"|"root=PARTLABEL=rootfs_$live") evidence=matches ;;
    '') evidence=unspecified ;;
    *) stop 'Root argument does not match the reported slot.' ;;
esac
header=$(hexdump -v -s 2048 -n 12 -e '12/1 "%02x"' "$misc")
[ "$header" = 000000004243414201020000 ] || stop 'Unknown boot-control header.'
echo "TP-Link ER701-5G-Outdoor, running slot $live, kernel $(uname -r)"
echo "Root argument $evidence. Both boot and root pairs found by label on $disk. BCAB v1 header present."
echo "Slot A matches the recorded factory boot image: $stock_match"
echo 'Inventory only. No firmware, slot switch or write support for ER701.'
