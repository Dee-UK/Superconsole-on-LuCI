# Pure sysfs policy. The production init sets KB_SYS=/sys and sources its embedded profile.
kb_eq() { [ "$(cat "$KB_SYS/$1")" = "$2" ]; }
kb_flags() {
 kb_count=0
 for kb_mtd in "$KB_SYS"/class/mtd/mtd[0-9]*; do
  case ${kb_mtd##*/} in *ro) continue;; esac
  kb_value=$(cat "$kb_mtd/flags") || return 1
  kb_want=0
  [ "$1" = armed ] && [ "${kb_mtd##*/}" = "mtd$KB_MTD" ] && kb_want=1024
  [ $((kb_value & 1024)) = "$kb_want" ] || return 1
  kb_count=$((kb_count+1))
 done
 [ "$kb_count" = "$KB_MTD_COUNT" ]
}
kb_geometry() {
 kb_eq "class/mtd/mtd$KB_MTD/name" "$KB_ROOT_NAME" &&
 kb_eq "class/mtd/mtd$KB_MTD/offset" "$KB_OFFSET" &&
 kb_eq "class/mtd/mtd$KB_MTD/size" "$KB_SIZE" &&
 kb_eq "class/mtd/mtd$KB_MTD/erasesize" "$KB_ERASE" &&
 kb_eq "class/mtd/mtd$KB_MTD/writesize" "$KB_PAGE" &&
 kb_eq class/ubi/ubi0/mtd_num "$KB_MTD" &&
 [ ! -e "$KB_SYS/class/ubi/ubi1" ]
}
kb_volumes() {
 kb_eq class/ubi/ubi0_0/name rootfs &&
 kb_eq class/ubi/ubi0_0/type static &&
 kb_eq class/ubi/ubi0_0/skip_crc_check 0 &&
 kb_eq class/ubi/ubi0_0/upd_marker 0 &&
 kb_eq class/ubi/ubi0_0/corrupted 0 &&
 kb_eq class/ubi/ubi0_1/name rootfs_data &&
 kb_eq class/ubi/ubi0_1/type dynamic || return 1
 kb_bytes=$(cat "$KB_SYS/class/ubi/ubi0_0/data_bytes") || return 1
 case $kb_bytes in ''|*[!0-9]*) return 1;; esac
 [ "$kb_bytes" -gt 0 ] && [ "$kb_bytes" -le "$KB_MAX_ROOT" ]
}
kb_before_read() {
 kb_geometry && kb_volumes && kb_eq class/ubi/ubi0/ro_mode 1 && kb_flags initial
}
kb_after_read() {
 kb_volumes && kb_eq class/ubi/ubi0_0/crc_checked 1
}
