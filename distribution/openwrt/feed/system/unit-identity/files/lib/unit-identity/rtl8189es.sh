# RTL8188E/RTL8189ES per-unit RAM calibration profile (calibration contract v1, 128 bytes,
# compatibility magic ER701CAL) built on the unit from its own read-only factory records.
# Same rules as platform/kernel/common/wireless/rtl8189es/calibration/profile.py
# encode_verified, except the stock live-RF comparison: that is per-unit qualification
# evidence recorded once (qualification/kernel/ER701-FACTORY-RECORDS.md), not a runtime
# input. Never writes; refuses (prints nothing, returns 1) on any doubt.
#
# Factory partitions are addressed by GPT label only. Tests set UNIT_IDENTITY_PART_DIR to a
# directory of label-named fixture files.

ui_part_dev() {	# $1 partition label -> readable path
	if [ -n "$UNIT_IDENTITY_PART_DIR" ]; then
		[ -f "$UNIT_IDENTITY_PART_DIR/$1" ] && echo "$UNIT_IDENTITY_PART_DIR/$1"
		return 0
	fi
	local u d
	for u in /sys/class/block/*/uevent; do
		grep -qx "PARTNAME=$1" "$u" 2>/dev/null || continue
		d=${u%/uevent}; d=/dev/${d##*/}
		[ -b "$d" ] && { echo "$d"; return 0; }
	done
}

# Nine record lines (seven 28-hex arrays, decimal thermal and crystal) at a 512-aligned
# offset of a factory partition; nothing unless the whole record is well formed.
ui_rtl_record() {	# $1 device, $2 offset
	[ $(($2 % 512)) = 0 ] || return 1
	local r n
	r=$(dd if="$1" bs=512 skip=$(($2 / 512)) count=2 2>/dev/null | tr '\0' '\n' | head -9)
	n=$(echo "$r" | head -7 | grep -cE '^[0-9a-fA-F]{28}$')
	[ "$n" = 7 ] || return 1
	[ "$(echo "$r" | sed -n '8,9p' | grep -cE '^[0-9]{1,2}$')" = 2 ] || return 1
	echo "$r"
}

ui_rtl_octal() {	# hex string -> printf octal escapes
	echo "$1" | sed 's/../& /g' | while read -r line; do
		for b in $line; do printf '\\%03o' $((0x$b)); done
	done
}

ui_rtl_check_arrays() {	# record on stdin: the encoder's representability rules
	local i=0 line b first
	while read -r line; do
		i=$((i + 1))
		[ $i -le 7 ] || break
		first=
		for b in $(echo "$line" | sed 's/../& /g'); do
			b=$((0x$b))
			case $i in
				1|2|3|4) [ $b -le 63 ] || return 1 ;;
				5) [ $b = 0 ] || return 1 ;;
				6|7) [ -z "$first" ] && first=$b
				     [ $b = "$first" ] && [ $((b >> 4)) = $((b & 15)) ] || return 1 ;;
			esac
		done
	done
}

# Writes the 128-byte profile to $5. $1/$2 primary/redundant record partitions, $3 record
# offset, $4 MAC partition (single JSON "mac":"xx:xx:xx:xx:xx:xx" field).
ui_rtl8189es_profile() {
	local a b r1 r2 macdev mac ther xcap
	a=$(ui_part_dev "$1"); b=$(ui_part_dev "$2"); macdev=$(ui_part_dev "$4")
	[ -n "$a" ] && [ -n "$b" ] && [ -n "$macdev" ] || { UI_RTL_REASON="factory partition missing"; return 1; }
	r1=$(ui_rtl_record "$a" "$3") || { UI_RTL_REASON="primary record malformed"; return 1; }
	r2=$(ui_rtl_record "$b" "$3") || { UI_RTL_REASON="redundant record malformed"; return 1; }
	[ "$r1" = "$r2" ] || { UI_RTL_REASON="redundant factory records disagree"; return 1; }
	echo "$r1" | ui_rtl_check_arrays || { UI_RTL_REASON="factory record needs an unsupported mapping"; return 1; }
	ther=$(echo "$r1" | sed -n 8p); xcap=$(echo "$r1" | sed -n 9p)
	[ "$ther" -le 63 ] && [ "$xcap" -le 63 ] || { UI_RTL_REASON="thermal/crystal outside six-bit range"; return 1; }
	mac=$(tr '\0' '\n' < "$macdev" | grep -oE '"mac":"[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}"' | cut -d'"' -f4 | tr 'A-F' 'a-f' | sort -u)
	[ "$(echo "$mac" | grep -c .)" = 1 ] || { UI_RTL_REASON="primary MAC not unique"; return 1; }
	mac=$(ui_norm_mac "$mac")
	[ -n "$mac" ] || { UI_RTL_REASON="primary MAC not unicast/non-zero"; return 1; }
	{
		printf 'ER701CAL\001\000\000\000\000\000\000\000'
		printf "$(ui_rtl_octal "$(echo "$mac" | tr -d ':')")"
		printf "$(ui_rtl_octal "$(printf '%02x%02x' "$ther" "$xcap")")"
		printf "$(ui_rtl_octal "$(echo "$r1" | head -7 | tr -d '\n')")"
		printf '\000\000\000\000\000\000'
	} > "$5"
	[ "$(wc -c < "$5")" = 128 ] || { rm -f "$5"; UI_RTL_REASON="profile length"; return 1; }
}

# Writes every RTL8189ES_CALIBRATION profile under directory $1 (firmware-name relative),
# atomically and owner-readable only; removes a stale file when a profile is refused, so the
# driver never loads another unit's or an outdated profile. Status per firmware in
# ${UI_CAL_STATUS:-/tmp/unit-calibration}/<name>.state; messages to the kernel log (preinit
# has no syslog yet) or stderr in dry-run.
ui_rtl8189es_install() {
	local root=$1 e fw dst tmp st msg
	st=${UI_CAL_STATUS:-/tmp/unit-calibration}
	mkdir -p "$st"
	for e in $RTL8189ES_CALIBRATION; do
		set -- $(echo "$e" | tr '|' ' ')
		fw=$1; dst=$root/$fw
		mkdir -p "$(dirname "$dst")"
		tmp=$dst.tmp.$$
		if ui_rtl8189es_profile "$2" "$3" "$4" "$5" "$tmp" && [ "$(wc -c < "$tmp")" = 128 ]; then
			chmod 600 "$tmp" && mv -f "$tmp" "$dst"
			echo "loaded: $2/$3" > "$st/$(basename "$fw").state"
			msg="calibration $fw installed from factory $2/$3"
		else
			rm -f "$tmp" "$dst"
			echo "refused: ${UI_RTL_REASON:-profile not 128 bytes}" > "$st/$(basename "$fw").state"
			msg="calibration $fw refused: ${UI_RTL_REASON:-profile not 128 bytes}"
		fi
		if [ -n "$UNIT_IDENTITY_DRY_RUN" ]; then echo "log: $msg" >&2
		else echo "unit-identity: $msg" > /dev/kmsg 2>/dev/null || ui_log "$msg"; fi
	done
}
