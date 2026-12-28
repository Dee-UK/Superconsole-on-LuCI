# Fixed E5 firmware import on OpenWrt A. Require a kernel-enforced read-only
# inactive partition. Do not mount the stock settings or run stock code.
[ "$active:$kernel" = a:6.18.44-sc-mt6890.5 ] || fail 'OpenWrt A required'
match /dev/ubi0_0 "$rom"
records a
[ $(( $(cat /sys/class/mtd/mtd42/flags) & 1024 )) -eq 0 ] || fail 'stock B is not read-only'
[ ! -e /sys/class/ubi/ubi1 ] || fail 'UBI 1 busy'
for vol in 0 2 3; do
    sys=/sys/class/ubi/ubi$vol/mtd_num
    [ ! -f "$sys" ] || [ "$(cat "$sys")" != 42 ] || fail 'B already attached'
done
match ./radio-helper "$helper"
chmod 700 ./radio-helper
mkdir factory
mounted=no block=no attached=no
release_factory(){
 if [ "$mounted" = yes ]; then umount "$PWD/factory" || return 1; mounted=no; fi
 if [ "$block" = yes ]; then ubiblock --remove /dev/ubi1_0 || return 1; block=no; fi
 if [ "$attached" = yes ]; then ubidetach -d 1 || return 1; attached=no; fi
}
trap 'release_factory >/dev/null && rmdir factory' EXIT
trap 'exit 1' HUP INT TERM
ubiattach -m 42 -d 1 -b 2 >/dev/null
attached=yes
attr /sys/class/ubi/ubi1/mtd_num 42
attr /sys/class/ubi/ubi1/ro_mode 1
attr /sys/class/ubi/ubi1_0/name rootfs
attr /sys/class/ubi/ubi1_0/reserved_ebs 138
stock_rom /dev/ubi1_0
ubiblock --create /dev/ubi1_0 >/dev/null
block=yes
mount -t squashfs -o ro,nodev,nosuid,noexec /dev/ubiblock1_0 "$PWD/factory"
mounted=yes
./radio-helper "$action"
release_factory >/dev/null
records a
echo 'FACTORY PAIR VERIFIED'
