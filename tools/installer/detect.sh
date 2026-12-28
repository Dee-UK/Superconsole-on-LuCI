# No model-specific package is sent before this probe returns a single match.
set -eu
[ "$(id -u)" = 0 ] || { echo 'Root SSH is required.' >&2; exit 1; }
model=
choose() {
    [ -z "$model" ] || { echo 'Conflicting hardware identifiers.' >&2; exit 1; }
    model=$1
}
mtd() { [ "$(cat "/sys/class/mtd/mtd$1/name" 2>/dev/null || :)" = "$2" ]; }
mmc() { grep -qx "PARTNAME=$2" "/sys/class/block/mmcblk0p$1/uevent" 2>/dev/null; }
if mtd 27 boot_a && mtd 29 rootfs_a && mtd 40 boot_b && mtd 42 rootfs_b; then choose E5-250MA; fi
if mmc 26 boot_a && mmc 28 rootfs_a && mmc 39 boot_b && mmc 41 rootfs_b; then choose Y5-210MU; fi
# A TP-Link marker alone can only select a read-only candidate. It can
# never authorise a write, even on a generic MT6990 device tree.
if { [ -r /proc/device-tree/compatible ] && tr '\000' '\n' </proc/device-tree/compatible | grep -qx 'tplink,er701-5g-outdoor'; } ||
   grep -qx 'PARTNAME=tp_data' /sys/class/block/mmcblk*p*/uevent 2>/dev/null; then
    choose ER701
fi
firmware=$(uci -q get zwrt_common_info.common_config.wa_inner_version 2>/dev/null || :)
case "$firmware" in
*MC7510*)
    details=$(ubus -t 5 call system board 2>/dev/null || :)
    board=$(printf '%s\n' "$details" | sed -n 's/.*"board_name": "\([^"]*\)".*/\1/p')
    if [ -d /rom/ow25 ] || [ -f /tmp/ow25-supervision ]; then
        # The installed MC7510 can expose the generic board name. Never
        # admit it to the stock installer, even when the model matches.
        if [ "$board" = mediatek,evb6990_cpe_mt7990_emmc ] ||
           { [ "$board" = 'MediaTek generic board' ] && printf '%s\n' "$details" | grep -q '"model": "MediaTek evb6990_cpe_mt7990_emmc"'; }; then
            choose MC7510-OpenWrt
        else echo 'Unknown MC7510 board.' >&2; exit 1; fi
    else
        [ "$board" = mediatek,evb6990_cpe_mt7990_emmc ] || { echo 'Unknown MC7510 board.' >&2; exit 1; }
        choose MC7510
    fi ;;
esac
[ -n "$model" ] || { echo 'Unrecognised router. Expected E5-250MA, Y5-210MU, MC7510 or ER701.' >&2; exit 1; }
echo "$model"
