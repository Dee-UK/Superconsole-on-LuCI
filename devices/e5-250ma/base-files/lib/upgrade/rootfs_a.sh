# E5-250MA sysupgrade: rewrites slot A, from RAM, over the network.
# OpenWrt sources /lib/upgrade/*.sh in name order, so this file follows platform.sh and
# replaces the MT6890 family refusal on this board only.
#
# The root in rootfs_a is always rewritten. The signed kernel in boot_a is rewritten only when
# the image carries a different one and the running kernel lets boot_a be armed; an older
# kernel still accepts a root built for itself. misc and slot B are never touched.
# Image: tar of sysupgrade-e5-250ma/{CONTROL,rootfs_a.ubi[,boot_a.img]} (install/pack-sysupgrade.py).
E5_DIR=sysupgrade-e5-250ma
E5_BOOT_ARM=/sys/kernel/debug/e5_boot_a_arm

# Copied into the RAM system by stage2. All but sha256sum are for e5_rescue.
RAMFS_COPY_BIN="sha256sum ifconfig dropbear nft"
RAMFS_COPY_DATA="/etc/passwd /etc/group /etc/shadow /etc/shells /etc/dropbear/authorized_keys /etc/dropbear/dropbear_ed25519_host_key"

e5_field() { # <image> <key>; CONTROL is parsed, never sourced
	tar xOf "$1" $E5_DIR/CONTROL 2>/dev/null | sed -n "s/^$2=\([0-9a-z.-]*\)\$/\1/p"
}

e5_sha() { sha256sum "$@" | cut -d' ' -f1; }

# No hotplug runs in the RAM system and /dev is a plain tmpfs, so nodes of the detached UBI
# would stay behind. Remove them; nand.sh makes the new ones from sysfs.
e5_detach() {
	nand_detach_ubi rootfs_a || return 1
	rm -f /dev/ubi[0-9]* /dev/ubiblock*
}

e5_is() { [ "$(cat "$1" 2>/dev/null)" = "$2" ]; }

e5_boot_mtd() { echo "/dev/mtd$(find_mtd_index boot_a)"; }

# The image has a kernel other than the installed one.
e5_new_boot() {
	local want="$(e5_field "$1" boot_sha256)"
	[ -n "$want" ] && [ "$(e5_sha "$(e5_boot_mtd)")" != "$want" ]
}

e5_refuse() {
	v "E5 image refused: $1"
	return 74	# broken, so --force cannot override it
}

platform_check_image() {
	local img="$1" mtd sys bytes new_boot=

	[ "$(e5_field "$img" device)" = e5-250ma ] || { e5_refuse "not an E5-250MA root image"; return; }
	grep -qw bootslot=a "/proc/cmdline" || { e5_refuse "not running from slot A"; return; }
	e5_new_boot "$img" && [ -e "$E5_BOOT_ARM" ] && new_boot=1
	[ -n "$new_boot" ] || [ "$(e5_field "$img" kernel_notes_sha256)" = "$(e5_sha "/sys/kernel/notes")" ] ||
		{ e5_refuse "built for a different kernel, which the running one cannot install"; return; }

	mtd=$(find_mtd_index rootfs_a)
	sys=/sys/class/mtd/mtd$mtd
	[ -n "$mtd" ] && e5_is $sys/offset 325058560 && e5_is $sys/size 67108864 &&
		e5_is $sys/erasesize 262144 && e5_is $sys/writesize 4096 ||
		{ e5_refuse "rootfs_a is not the expected partition"; return; }
	e5_is $sys/bad_blocks 0 || { e5_refuse "rootfs_a has bad blocks"; return; }

	bytes=$(tar xOf "$img" $E5_DIR/rootfs_a.ubi 2>/dev/null | wc -c)
	[ "$bytes" -gt 0 ] && [ "$bytes" -le 67108864 ] && [ $((bytes % 262144)) = 0 ] &&
		[ "$(tar xOf "$img" $E5_DIR/rootfs_a.ubi | e5_sha)" = "$(e5_field "$img" ubi_sha256)" ] ||
		{ e5_refuse "damaged or incomplete download"; return; }

	[ -n "$new_boot" ] || return 0
	sys=/sys/class/mtd/mtd$(find_mtd_index boot_a)
	e5_is $sys/offset 290455552 && e5_is $sys/size 33554432 &&
		e5_is $sys/erasesize 262144 && e5_is $sys/writesize 4096 && e5_is $sys/bad_blocks 0 ||
		{ e5_refuse "boot_a is not the expected partition, or has bad blocks"; return; }
	[ "$(tar xOf "$img" $E5_DIR/boot_a.img | wc -c)" -eq 33554432 ] &&
		[ "$(tar xOf "$img" $E5_DIR/boot_a.img | e5_sha)" = "$(e5_field "$img" boot_sha256)" ] ||
		{ e5_refuse "damaged kernel in the download"; return; }
}

# The LAN address, read while uci still exists, for e5_rescue.
platform_pre_upgrade() {
	uci -q get network.lan.ipaddr | sed 's,[ /].*,,' > /tmp/e5-lan
}

# stage2 calls this just before it stops the services; platform_pre_upgrade is too late.
# The first network upgrade cut the cellular session off, and the modem then gave no IPv4
# address until the next restart. The session file goes once the modem has closed it.
indicate_upgrade() {
	local s i n=0
	. /etc/diag.sh
	set_state upgrade
	for s in /var/run/cellular/*; do
		[ -f "$s" ] || continue
		i=${s##*/}
		v "Closing cellular connection $i"
		ifdown "$i"
		while [ -f "$s" ] && [ $((n += 1)) -le 20 ]; do sleep 1; done
		[ ! -f "$s" ] || v "Cellular connection $i did not close; continuing"
	done
}

# The written root must attach with the board's layout and read back exactly.
e5_root_ok() {
	local img="$1" ubi vol sys
	ubi=$(nand_find_ubi rootfs_a)
	[ -n "$ubi" ] || return 1
	vol=$(nand_find_volume $ubi rootfs)
	sys=/sys/class/ubi/$ubi
	[ "$vol" = ${ubi}_0 ] && e5_is ${sys}_0/type static &&
		e5_is ${sys}_1/name rootfs_data && e5_is ${sys}_1/type dynamic &&
		e5_is ${sys}_0/data_bytes "$(e5_field "$img" root_bytes)" &&
		[ "$(e5_sha "/dev/$vol")" = "$(e5_field "$img" root_sha256)" ]
}

# A write or settings restore failed. Keep the RAM system up and reachable
# with the owner's existing SSH key, so slot A can be written again without a UART.
e5_rescue() {
	local ip dev=eth0
	ip=$(cat /tmp/e5-lan 2>/dev/null)
	v "E5 ${2:-slot A write verification failed}. DO NOT POWER OFF. SSH to ${ip:=192.168.1.1}; the image is $1"
	[ -e "/sys/class/net/eth0/brport" ] && dev=br-lan
	mkdir -p /root /var/run
	nft flush ruleset
	ifconfig eth0 up
	ifconfig $dev "$ip" netmask 255.255.255.0 up
	dropbear -s -p "$ip:22" -r /etc/dropbear/dropbear_ed25519_host_key
	while :; do sleep 60; done
}

# The whole partition is written and must read back exactly.
e5_write_boot() {
	local img="$1" try
	printf 'RUN-E5-BOOT-A\n' > "$E5_BOOT_ARM"
	for try in 1 2 3; do
		v "Writing boot_a, attempt $try"
		tar xOf "$img" $E5_DIR/boot_a.img | mtd -q write - boot_a
		sync
		echo 3 > "/proc/sys/vm/drop_caches"
		[ "$(e5_sha "$(e5_boot_mtd)")" = "$(e5_field "$img" boot_sha256)" ] && return 0
	done
	return 1
}

# nand_restore_config moves its argument before it knows the volume can
# unmount. Keep the requested archive in RAM for rescue until that succeeds.
e5_restore_config() {
	local src=/tmp/sysupgrade.tgz stage=/tmp/e5-restore.tgz
	[ -f "$src" ] || [ -z "$UPGRADE_BACKUP" ] || return 1
	[ -f "$src" ] || return 0
	cp "$src" "$stage" && nand_restore_config "$stage" || {
		rm -f "$stage"
		return 1
	}
	rm -f "$src"
}

platform_do_upgrade() {
	local img="$1" ubi=/tmp/rootfs_a.ubi mtd try

	# Checked again here: this is the last point at which nothing has been written.
	{ [ -z "$UPGRADE_BACKUP" ] || [ -s /tmp/sysupgrade.tgz ]; } &&
		platform_check_image "$img" &&
		tar xOf "$img" $E5_DIR/rootfs_a.ubi > $ubi &&
		[ "$(e5_sha $ubi)" = "$(e5_field "$img" ubi_sha256)" ] &&
		e5_detach || {
		v "E5 upgrade stopped before writing; restarting the installed system"
		sync
		reboot -f
		return 1
	}

	mtd=$(find_mtd_index rootfs_a)
	CI_UBIPART=rootfs_a
	for try in 1 2 3; do	# no seq in the RAM system
		v "Writing rootfs_a, attempt $try"
		ubiformat /dev/mtd$mtd -y -q -f $ubi && ubiattach -m $mtd && e5_root_ok "$img" && {
			e5_new_boot "$img" && [ -e "$E5_BOOT_ARM" ] && { e5_write_boot "$img" || break; }
			e5_restore_config || {
				sync
				e5_rescue "$img" "image verified but settings restore failed"
			}
			sync
			return 0	# do_stage2 reboots
		}
		e5_detach
	done
	e5_rescue "$img"
}
