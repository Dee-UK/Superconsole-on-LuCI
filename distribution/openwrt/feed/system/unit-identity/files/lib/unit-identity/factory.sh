# Shared read-only access to the board's factory identity partition (unit-identity).
# Never writes: the partition is mounted read-only after its geometry is checked, and NAND
# write protection is not touched. Board parameters: /lib/board-identity/<board>.conf.
# Tests set UNIT_IDENTITY_FACTORY_DIR to an already prepared tree.

ui_log() { if [ -n "$UNIT_IDENTITY_DRY_RUN" ]; then echo "log: $*" >&2; else logger -t unit-identity "$*"; fi; }

ui_load_conf() {
	. /lib/functions.sh
	UI_CONF=${UNIT_IDENTITY_CONF:-/lib/board-identity/$(board_name 2>/dev/null).conf}
	[ -r "$UI_CONF" ] || return 1
	. "$UI_CONF"
}

# Sets UI_FACTORY to a directory holding the factory files; UI_MNT when this call mounted it.
ui_factory_open() {
	UI_MNT=
	if [ -n "$UNIT_IDENTITY_FACTORY_DIR" ]; then UI_FACTORY=$UNIT_IDENTITY_FACTORY_DIR; return 0; fi
	local p dev=
	for p in /sys/class/mtd/mtd[0-9]*; do
		[ "$(cat "$p/name" 2>/dev/null)" = "$FACTORY_MTD_NAME" ] || continue
		if [ "$(cat "$p/size")" != "$FACTORY_MTD_SIZE" ] || [ "$(cat "$p/offset")" != "$FACTORY_MTD_OFFSET" ]; then
			ui_log "factory partition geometry differs"; return 1
		fi
		dev=/dev/mtdblock${p##*/mtd}
	done
	[ -b "$dev" ] || { ui_log "factory partition not found"; return 1; }
	UI_MNT=$(mktemp -d /tmp/unit-factory.XXXXXX)
	mount -t "$FACTORY_FS" -o ro "$dev" "$UI_MNT" || { rmdir "$UI_MNT"; UI_MNT=; ui_log "factory partition not mountable read-only"; return 1; }
	UI_FACTORY=$UI_MNT
}

ui_factory_close() { [ -z "$UI_MNT" ] || { umount "$UI_MNT" 2>/dev/null; rmdir "$UI_MNT" 2>/dev/null; UI_MNT=; }; }

# Lower-case colon form of a valid unicast, non-zero MAC; empty otherwise.
ui_norm_mac() {
	local m
	m=$(echo "$1" | tr 'A-F' 'a-f' | tr -d ' \n')
	case "$m" in ????????????) m=$(echo "$m" | sed 's/../&:/g; s/:$//');; esac
	echo "$m" | grep -qE '^[0-9a-f]{2}(:[0-9a-f]{2}){5}$' || return 0
	[ -n "$(echo "$m" | tr -d '0:')" ] || return 0
	[ $(( 0x${m%%:*} & 1 )) = 0 ] || return 0
	echo "$m"
}

# Value of "option NAME VALUE" in a UCI-format factory file.
ui_field() {
	sed -n "s/^[[:space:]]*option[[:space:]]\{1,\}$2[[:space:]]\{1,\}['\"]\{0,1\}\([0-9A-Fa-f:]\{12,17\}\)['\"]\{0,1\}[[:space:]]*\$/\1/p" "$1" | head -1
}

# Hex of COUNT bytes at OFFSET of FILE (no separators).
ui_hex() { dd if="$1" bs=1 skip="$2" count="$3" 2>/dev/null | hexdump -v -e '1/1 "%02x"'; }
