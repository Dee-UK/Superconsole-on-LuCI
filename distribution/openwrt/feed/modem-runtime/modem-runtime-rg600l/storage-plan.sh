#!/bin/sh
# Resolve the preserved Y5 provisioning layout. This command only emits a plan.
set -eu
cmdline=${1:-/proc/cmdline}
blockdir=${2:-/sys/class/block}
policy=${3:-/usr/share/superconsole/y5-storage.tsv}

fail() { printf '%s\n' "$*" >&2; exit 1; }

resolve() {
    expected_label=$1
    expected_sectors=$2
    found=
    for part in "$blockdir"/"${disk}"p*; do
        [ -f "$part/uevent" ] || continue
        label=$(sed -n 's/^PARTNAME=//p' "$part/uevent")
        [ "$label" = "$expected_label" ] || continue
        [ -z "$found" ] || fail "Duplicate GPT label: $expected_label"
        [ "$(cat "$part/size")" = "$expected_sectors" ] ||
            fail "Incorrect capacity for GPT label: $expected_label"
        found=${part##*/}
    done
    [ -n "$found" ] || fail "Missing GPT label: $expected_label"
    printf '/dev/%s\n' "$found"
}

slot=
root=
set -f
for arg in $(cat "$cmdline"); do
    case "$arg" in
        bootslot=*)
            [ -z "$slot" ] || fail 'Duplicate LK slot selector'
            case "$arg" in
                bootslot=a|bootslot=b) slot=${arg#bootslot=} ;;
                *) fail 'Invalid LK slot selector' ;;
            esac
            ;;
        root=*)
            [ -z "$root" ] || fail 'Duplicate LK root selector'
            root=${arg#root=}
            ;;
    esac
done
set +f
case "$root" in
    /dev/mmcblk[0-9]p[0-9]*) disk=${root#/dev/}; disk=${disk%p*} ;;
    *) fail 'Expected an LK-selected eMMC partition' ;;
esac
[ -n "$slot" ] || fail 'Missing LK slot selector'
[ "$(resolve "rootfs_$slot" 131072)" = "$root" ] ||
    fail 'LK slot and labelled root disagree'

# Buffer the entire result so no partial plan is consumed on a late failure.
emit_plan() {
    while read -r label sectors mountpoint; do
        case "$label" in ''|'#'*) continue ;; esac
        case "$label" in *_SLOT) label=${label%_SLOT}_$slot ;; esac
        device=$(resolve "$label" "$sectors") || exit 1
        printf '%s\t%s\t%s\n' "$device" "$mountpoint" ext4
    done < "$policy"
}
plan=$(emit_plan) || exit 1
[ -n "$plan" ] || fail 'Empty provisioning plan'
printf '%s\n' "$plan"
