#!/bin/sh
# The modem's side of the MC7510 installer. The installer unpacks this folder on the modem and
# runs one step at a time. Lines starting "= " are results, "- " progress and "! " the error.
# Runs on ZTE's own system with the tools that system has. Partitions are found by name.
# Never touched: the preloader, NVRAM, IMEI and calibration data, and the running slot's
# firmware. Only the other slot and the boot choice are written, plus files under /data,
# /usr/share/superconsole and /etc for the SuperConsole app on ZTE's side.
set -eu
umask 077
W=$(cd "$(dirname "$0")" && pwd -P)
[ -n "$W" ] && [ "$W" != / ] && [ -f "$W/modem.sh" ] || exit 1
. "$W/boot-preference.sh"
DATA=/data/superconsole-mc7510
OWNER=/data/superconsole-mc7510-network
STOCK_APP=/data/superconsole-stock-app
UPPER=/overlay/upper
# Everything ZTE's own updater copies between the slots, except the root file system.
FIRMWARE='connsys_gnss md1img md1dsp spmfw pi_img dpm medmcu sspm mcupm lk tee boot web'
SHARED='mcf1 mcf2'
# The app's own start script. An earlier trial may have left one on the settings partition.
APP_START='etc/init.d/superconsole25 etc/rc.d/S99superconsole25 etc/rc.d/K10superconsole25'

result() { echo "= $1=$2"; }
say() { echo "- $*"; }
fail() { echo "! $*"; exit 1; }
part() {
	local u
	for u in /sys/class/block/*/uevent; do
		grep -qx "PARTNAME=$1" "$u" || continue
		u=${u%/uevent}; echo "/dev/${u##*/}"; return 0
	done
	return 1
}
need() { part "$1" || fail "partition $1 not found"; }
bytes() { echo $(($(cat "/sys/class/block/${1##*/}/size") * 512)); }
hash() { sha256sum | cut -c1-64; }
LIVE=$(ow25_running_slot) || LIVE=
OTHER=
[ -z "$LIVE" ] || OTHER=$(ow25_other_slot "$LIVE")
capital() { echo "$1" | tr ab AB; }
block() { ow25_bcab "$MISC" 2048 32; }

# Writes the boot choice. Each entry is priority, tries, known good, type.
choose() { # LIVE_ENTRY OTHER_ENTRY
	local a b want
	if [ "$LIVE" = a ]; then a=$1 b=$2; else a=$2 b=$1; fi
	want=000000004243414201020000${a}00${b}0000000000000000000000
	printf "$(echo "$want" | sed 's/../\\x&/g')" | dd of="$MISC" bs=1 seek=2048 count=32 conv=notrunc 2>/dev/null
	sync; echo 3 > /proc/sys/vm/drop_caches
	[ "$(block)" = "$want" ] || fail "the boot choice did not read back correctly"
}

tidy() {
	local m
	for m in root live check; do
		if grep -q " $W/$m " /proc/mounts; then umount "$W/$m"; fi
	done
}

# ZTE's system mounts what it finds in the other slot; nothing may use it while it is written.
release() { # DEVICE
	local at
	for at in $(awk -v d="$(cat "/sys/class/block/${1##*/}/dev")" '$3 == d {print $5}' /proc/self/mountinfo); do
		umount "$at" || fail "$at is in use"
	done
}

copy() { # NAME: running slot to other slot
	local from to sum
	from=$(need "${1}_$LIVE"); to=$(need "${1}_$OTHER")
	[ "$(bytes "$from")" = "$(bytes "$to")" ] || fail "the two $1 partitions differ in size"
	if [ "$(hash < "$from")" = "$(hash < "$to")" ]; then say "$1 already matches"; return 0; fi
	release "$to"
	# Some of these stay mounted and may change, so check against what was read.
	sum=$(tee "$to" < "$from" | hash); sync
	echo 3 > /proc/sys/vm/drop_caches
	[ "$(hash < "$to")" = "$sum" ] || fail "$1 did not read back correctly"
	say "$1 copied"
}

facts() {
	local t missing= name a b f changed=
	result user "$(id -u)"
	result slot "${LIVE:-unknown}"
	if [ -d /rom/ow25 ] || [ -f /tmp/ow25-supervision ]; then result system openwrt; else result system zte; fi
	result board "$(ubus -t 5 call system board 2>/dev/null | sed -n 's/.*"board_name": "\([^"]*\)".*/\1/p')"
	result firmware "$(uci -q get zwrt_common_info.common_config.wa_inner_version || :)"
	result boot "$(cat /proc/sys/kernel/random/boot_id)"
	result lan "$(uci -q get network.lan.ipaddr || :)"
	result clock "$(date +%s)"
	if uci -q get zwrt_zte_mdm.device_info.modem_msn 2>/dev/null | grep -qx '[0-9]\{12\}'; then result serial ok; else result serial missing; fi
	if uci -q get network.zte_lan_device >/dev/null; then result bridge ok; else result bridge missing; fi
	for t in awk cmp dd find gunzip head hexdump lua mount openssl sed sha256sum sync tar tee ubus uci umount; do
		command -v $t >/dev/null || missing="$missing $t"
	done
	result tools "${missing# }"
	missing=
	for name in $FIRMWARE $SHARED rootfs; do
		a=$(part "${name}_a") && b=$(part "${name}_b") && [ "$(bytes "$a")" = "$(bytes "$b")" ] || missing="$missing $name"
	done
	[ -n "$MISC" ] || missing="$missing misc"
	result partitions "${missing# }"
	[ -z "$MISC" ] || result bootblock "$(block)"
	# What the kernel started from must be the running slot's root.
	if [ -n "$LIVE" ] && tr ' ' '\n' < /proc/cmdline | grep -qx "root=$(part "rootfs_$LIVE")"; then result root ok; else result root unexpected; fi
	# A changed or deleted copy of these on the shared settings partition would hide the new system's own.
	for f in sbin/procd sbin/ubusd etc/init.d/network etc/init.d/dnsmasq etc/init.d/firewall etc/init.d/zmtk_boot_done \
		etc/init.d/mipc_wan.init etc/init.d/superconsole-network etc/init.d/superconsole-shutdown \
		etc/init.d/zz_ow25_bootstrap_done etc/rc.d/K01superconsole-shutdown etc/rc.d/K11superconsole-network \
		etc/rc.d/S98superconsole-network etc/rc.d/S99zz_ow25_bootstrap_done lib/functions/procd.sh etc/sc-vendor-init ow25; do
		if [ -e "$UPPER/$f" ] || [ -L "$UPPER/$f" ]; then changed="$changed $f"; fi
	done
	for f in $APP_START; do [ ! -c "$UPPER/$f" ] || changed="$changed $f"; done
	result changed "${changed# }"
	result tmpfree "$(df -k /tmp | awk 'END{print $(NF-2)}')"
	result memory "$(awk '/^MemAvailable/{print $2}' /proc/meminfo)"
	result datafree "$(df -k /data | awk 'END{print $(NF-2)}')"
	if [ -s $DATA/local/rpcd ]; then result settings kept; else result settings none; fi
	if [ -d /usr/share/superconsole ]; then result stockapp installed; else result stockapp none; fi
	if grep -q "^config login 'superconsole'" /etc/config/rpcd; then result stocklogin yes; else result stocklogin no; fi
	if netstat -ltn 2>/dev/null | grep -q ':8443 '; then result port8443 used; else result port8443 free; fi
}

# The OpenWrt root: this modem's own ZTE root, edited, with our files over it.
build() {
	local root size
	tidy
	[ ! -e "$W/root.img" ] || fail "already built"
	mkdir "$W/live" "$W/edits" "$W/root"
	root=$(need "rootfs_$LIVE"); size=$(bytes "$root")
	say "Reading ZTE's system from slot $(capital "$LIVE")"
	mount -t squashfs -o ro "$root" "$W/live"
	[ ! -e "$W/live/ow25" ] || fail "slot $(capital "$LIVE") does not hold ZTE's own system"
	lua "$W/edit-root.lua" "$W/live" "$W/edits" > "$W/edit.log" 2>&1 || fail "ZTE's system could not be prepared: $(head -1 "$W/edit.log")"
	# Read-only layers, ours on top. The memory disk needs no special features for this.
	mount -t overlay overlay -o "ro,lowerdir=$W/openwrt:$W/edits:$W/live" "$W/root"
	(cd "$W/root" && find . | wc -l) > "$W/nodes"
	say "Packing the OpenWrt system. This takes a few minutes"
	"$W/squashfs/lib/ld-linux-aarch64.so.1" --library-path "$W/squashfs/lib" "$W/squashfs/bin/mksquashfs" \
		"$W/root" "$W/root.img" -noappend -no-progress -no-xattrs -all-root -comp xz -b 262144 -mem 256M > "$W/pack.log" 2>&1 ||
		fail "packing failed: $(tail -1 "$W/pack.log")"
	[ "$(wc -c < "$W/root.img")" -le "$size" ] || fail "the OpenWrt system is too big for its slot"
	tidy
	result image "$(wc -c < "$W/root.img")"
}

# Sign-in for ZTE's side. rpcd there can only check MD5-crypt hashes.
login() { # HASH
	awk -v q="'" '/^config /{skip = ($2 == "login" && $3 == q "superconsole" q)} !skip' /etc/config/rpcd > "$W/rpcd"
	cat >> "$W/rpcd" <<-EOF

	config login 'superconsole'
		option username 'superconsole'
		option password '$1'
		option timeout '1800'
		list read 'superconsole-host'
		list write 'superconsole-host'
	EOF
	[ "$(uci -q -c "$W" get rpcd.superconsole.username)" = superconsole ] || fail "the sign-in could not be prepared"
	cat "$W/rpcd" > /etc/config/rpcd
}

stock() { # HASH or -
	local id dir acl=/usr/share/rpcd/acl.d/superconsole-host.json i=0
	id=$(sed -n 's/^  "id": "\([0-9a-f]*\)",$/\1/p' "$W/stock-app/build.json"); [ -n "$id" ] || fail "the SuperConsole app has no version"
	dir=$STOCK_APP/$id
	[ "$1" = - ] || login "$1"
	mkdir -p "${acl%/*}" $STOCK_APP
	cat "$W/stock-app/payload$acl" > $acl; chmod 644 $acl
	/etc/init.d/rpcd reload
	until ubus -t 2 list session >/dev/null 2>&1; do i=$((i + 1)); [ $i -lt 10 ] || fail "ZTE's sign-in service did not come back"; sleep 1; done
	if (cd / && sha256sum -c -s "$W/stock-app/payload.sha256" 2>/dev/null); then
		say "The SuperConsole app on ZTE's side is already this version"
		return 0
	fi
	[ ! -e "$dir" ] || dir=$dir.$(date +%s)
	cp -a "$W/stock-app" "$dir"
	set -- install.sh rollback.sh
	[ ! -d /usr/share/superconsole ] || set -- update.sh "update.sh revert"
	if ! (umask 022; sh "$dir/$1") > "$W/stock.log" 2>&1; then
		(umask 022; sh "$dir/"$2) >> "$W/stock.log" 2>&1 || :
		fail "the SuperConsole app could not be installed: $(grep -m 1 -E '^(install|update): ' "$W/stock.log" || tail -1 "$W/stock.log")"
	fi
	(cd / && sha256sum -c -s "$dir/payload.sha256") || fail "the SuperConsole app did not install completely"
	say "SuperConsole app installed on ZTE's side"
}

# The other slot: ZTE's matching firmware from the running slot, then the OpenWrt root.
write() {
	local name to n
	[ -s "$W/root.img" ] || fail "nothing to write"
	# Until everything is written and read back, only the running slot can start.
	choose 0f020100 00000000
	for name in $SHARED $FIRMWARE; do copy "$name"; done
	to=$(need "rootfs_$OTHER"); n=$(wc -c < "$W/root.img")
	release "$to"
	say "Writing the OpenWrt system to slot $(capital "$OTHER")"
	dd if="$W/root.img" of="$to" bs=1048576 2>/dev/null; sync
	echo 3 > /proc/sys/vm/drop_caches
	[ "$(head -c "$n" "$to" | hash)" = "$(hash < "$W/root.img")" ] || fail "the OpenWrt system did not read back correctly"
	mkdir -p "$W/check"
	mount -t squashfs -o ro "$to" "$W/check"
	(cd "$W/check" && sha256sum -c -s "$W/openwrt.sha256") || fail "the OpenWrt system is incomplete"
	[ "$(cd "$W/check" && find . | wc -l)" = "$(cat "$W/nodes")" ] || fail "the OpenWrt system has missing files"
	tidy
	say "Slot $(capital "$OTHER") written and read back"
}

# What OpenWrt expects on the data partition. Settings from an earlier install are kept.
state() { # HASH or -
	local app owner
	app=$(cat "$W/openwrt/ow25/consolidated/APP"); owner=$(cat "$W/openwrt/ow25/consolidated/OWNER")
	mkdir -p $DATA/releases $DATA/state $DATA/accepted $DATA/local $OWNER/releases
	chmod 700 $DATA $DATA/releases $DATA/state $DATA/accepted $DATA/local $OWNER $OWNER/releases
	if [ "$1" != - ]; then
		cat > $DATA/local/rpcd.new <<-EOF
		config rpcd
			option socket /var/run/ubus/ubus.sock
			option timeout 30

		config login 'superconsole'
			option username 'superconsole'
			option password '$1'
			list read '*'
		EOF
		mv $DATA/local/rpcd.new $DATA/local/rpcd
	fi
	[ -s $DATA/local/rpcd ] || fail "no SuperConsole password is set"
	hash < "$W/openwrt/ow25/consolidated/app/MANIFEST" > "$DATA/accepted/$app"
	rm -f $DATA/current $OWNER/current $DATA/previous $DATA/rollback $DATA/state/known-good $DATA/state/boot-attempts $DATA/state/boot-disabled
	ln -s "releases/$app" $DATA/current
	ln -s "releases/$owner" $OWNER/current
	(cd / && rm -f $APP_START)
	echo > $OWNER/boot-enabled
	echo > $DATA/state/primary-management.enabled
	echo > /overlay/ow25-network-boot.enabled
	echo > /overlay/ow25-trial.armed
	sync
}

# One try for the new slot. If it does not start properly, the modem returns to this one.
arm() {
	if [ "$LIVE" = a ]; then set -- 0f0201000000000000; else set -- 00000000000f020100; fi
	[ "$(block)" = "000000004243414201020000${1}0000000000000000000000" ] || fail "the boot choice changed during the installation"
	choose 0e020100 0f010000
}

# After the restart: which system is running, and has the new slot been accepted?
outcome() {
	result slot "$LIVE"
	result boot "$(cat /proc/sys/kernel/random/boot_id)"
	if [ -d /rom/ow25 ]; then result system openwrt; else result system zte; fi
	if [ "$(ow25_bcab "$MISC" "$(ow25_slot_offset "$LIVE")" 4)" = 0f020100 ]; then result accepted yes; else result accepted no; fi
	result lan "$(uci -q get network.lan.ipaddr || :)"
}

# What the new slot wrote before the modem gave up on it.
log() {
	local f
	for f in /overlay/ow25-boot/guard.log $(ls -t $OWNER/log/owner-*.log 2>/dev/null | head -1); do
		[ ! -s "$f" ] || { say "$f:"; tail -15 "$f" | sed 's/^/-   /'; }
	done
}

MISC=$(part misc) || MISC=
step=${1:-}
trap tidy EXIT
case "$step" in
facts | outcome | log) $step ;;
unpacked) (cd "$W" && sha256sum -c -s SHA256SUMS) || fail "the files did not arrive intact"; result unpacked ok ;;
build | write | arm) [ -n "$LIVE" ] && [ -n "$MISC" ] || fail "running slot unknown"; $step ;;
stock | state) IFS= read -r secret; $step "$secret" ;;
restart) (sleep 2; reboot) >/dev/null 2>&1 </dev/null & ;;
*) fail "unknown step" ;;
esac
