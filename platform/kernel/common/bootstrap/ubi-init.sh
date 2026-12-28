#!/bin/sh
# Boot contract v1: static UBI integrity before the board's bounded write-arm operation.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
KB_SYS=/sys
. /etc/kernel-bootstrap/profile || exit 1
. /lib/kernel-bootstrap/ubi-policy.sh || exit 1
kb_fail() {
 echo "Kernel UBI bootstrap failed: $*" >/dev/console
 sync; sleep 2; reboot -f
 exit 1
}
mount -t proc proc /proc || kb_fail proc
mount -t sysfs sysfs /sys || kb_fail sysfs
mount -t devtmpfs devtmpfs /dev || kb_fail devtmpfs
mount -t debugfs debugfs /sys/kernel/debug || kb_fail debugfs
kb_before_read || kb_fail initial-policy
# Opening a static volume with skip_check=0 triggers the kernel's full LEB CRC check.
# Read to EOF, propagate IO failure, then demand the kernel's successful CRC status.
cat /dev/ubi0_0 >/dev/null || kb_fail static-read
kb_after_read || kb_fail static-integrity
"$KB_ARM" || kb_fail root-arm
kb_flags armed || kb_fail armed-flags
if [ -b /dev/ubiblock0_0 ]; then ubiblock --remove /dev/ubi0_0 || kb_fail remove-block; fi
ubidetach /dev/ubi_ctrl -m "$KB_MTD" || kb_fail detach
ubiattach /dev/ubi_ctrl -m "$KB_MTD" -d 0 -f || kb_fail attach
kb_geometry && kb_volumes && kb_eq class/ubi/ubi0/ro_mode 0 && kb_flags armed || kb_fail reattach-policy
cat /dev/ubi0_0 >/dev/null || kb_fail reattach-read
kb_after_read || kb_fail reattach-integrity
if [ ! -b /dev/ubiblock0_0 ]; then ubiblock --create /dev/ubi0_0 || kb_fail create-block; fi
mount -t squashfs -o ro /dev/ubiblock0_0 /newroot || kb_fail root-mount
[ -x /newroot/sbin/init ] && [ -x /newroot/sbin/mount_root ] || kb_fail root-userspace
umount /sys/kernel/debug || kb_fail debug-unmount
mount -o move /proc /newroot/proc || kb_fail move-proc
mount -o move /sys /newroot/sys || kb_fail move-sys
mount -o move /dev /newroot/dev || kb_fail move-dev
unset INITRAMFS
exec switch_root -c /dev/console /newroot /sbin/init
kb_fail switch-root
