#!/bin/sh
# Run once on rooted stock B from a private staging directory containing these
# scripts, button.js and the approved padded boot_a digest.
set -eu
umask 077
dir=/etc/openwrt-return
init=/etc/init.d/openwrt-return
[ "$(id -u)" = 0 ] && grep -qw 'bootslot=b' /proc/cmdline || exit 1
if [ -e "$dir" ] || [ -e "$init" ]; then
	[ -x "$init" ] && [ -f "$dir/approved.sha256" ] && [ -f "$dir/lan" ] || exit 1
fi
[ "$(cat /sys/class/mtd/mtd27/name)" = boot_a ] && [ "$(cat /sys/class/mtd/mtd3/name)" = misc ] || exit 1
grep -Eq '^[a-f0-9]{64}$' boot.sha256 && [ "$(wc -c < boot.sha256)" -eq 65 ] || exit 1
(printf '%s  /dev/mtd27ro\n' "$(cat boot.sha256)"
 echo '0c4a430f2473e16e24aad08826afd8aeed376355085de1f12bfe5c52e1ae2065  /sbin/quec_bootctrl'
 echo '6ca6be4d2b964fbf11b85f9b9ab4a64f89cb2d48b438110663fe768e8374b567  /lib/upgrade/bootctrl.sh') > approved.sha256
sha256sum -c approved.sha256
ip=$(uci -q get network.lan.ipaddr)
case "$ip" in ''|*[!0-9.]*|0.*|127.*) exit 1;; esac
printf '%s\n' "$ip" > lan
[ -s /etc/web/conf/server.crt ] && [ -s /etc/web/conf/server.key ] || exit 1
[ -s button.js ] && sh -n openwrt && sh -n openwrt-return.init || exit 1
if [ -x "$init" ]; then
	"$init" stop
	if grep -q ' /etc/web/conf/app.conf ' /proc/mounts; then
		grep -q ':8444/cgi-bin/openwrt' /etc/web/conf/app.conf || exit 1
		umount /etc/web/conf/app.conf
	fi
	if grep -q ' /etc/web/views/index.html ' /proc/mounts; then
		grep -q 'Restart into OpenWrt' /etc/web/views/index.html || exit 1
		umount /etc/web/views/index.html
	fi
fi
mkdir -p "$dir/www/cgi-bin"
cp approved.sha256 lan button.js "$dir/"
cp openwrt "$dir/www/cgi-bin/"
cp openwrt-return.init "$init"
chmod 600 "$dir/approved.sha256"
chmod 700 "$init" "$dir"
# uhttpd requires the CGI executable mode even when running as the directory owner.
chmod 755 "$dir/www/cgi-bin/openwrt"
"$init" enable
"$init" start
# The stock application caches the template when it starts. On later boots
# the return service binds the page before the stock application is started.
grep -q 'Restart into OpenWrt' /etc/web/views/index.html || exit 1
grep -q ':8444/cgi-bin/openwrt' /etc/web/conf/app.conf || exit 1
/etc/init.d/memohi restart
