#!/bin/sh
# Development test of the selected installer (sc25-install.sh): housekeeping, an
# already-installed release, and the return from a release that does not start.
# Runs as root on a Linux test VM, in a private mount namespace with /data on tmpfs.
# Usage: sudo sh test-sc25-install.sh DIR-WITH-sc25-install.sh-AND-sc25-select.sh
set -eu
S=$(cd "$1" && pwd)
mkdir -p /data
exec unshare -m sh -eu -c '
S=$1; H=/data/superconsole-mc7510
mount -t tmpfs t /data
mkdir -p /tmp/run; mount -t tmpfs t /tmp/run
mkdir -p /tmp/sc25-install-test-in
# A release whose service records calls and refuses to start if its ID says bad;
# its release-tool installs a copy of itself under the requested ID.
mk() {
	d=$H/releases/$1
	mkdir -p "$d/bin" "$d/tools/bin" "$H/accepted"
	cp "$S/sc25-install.sh" "$S/sc25-select.sh" "$d/bin/"
	ln -s "$(command -v mv)" "$d/tools/bin/mv"
	cat > "$d/bin/sc25-service.sh" <<"EOF"
#!/bin/sh
r=$(basename "$(cd "$(dirname "$0")/.." && pwd -P)")
echo "$1 $r" >> /data/calls
case "$1:$r" in start:*-bad-*) exit 1 ;; esac
EOF
	cat > "$d/bin/release-tool" <<"EOF"
#!/bin/sh
src=$(cd "$(dirname "$0")/.." && pwd -P); new=/data/superconsole-mc7510/releases/$4
mkdir "$new"; cp -R "$src/bin" "$src/tools" "$new/"; echo "$4" > "$new/MANIFEST"
EOF
	chmod +x "$d/bin/"*
	echo "$1" > "$d/MANIFEST"
	sha256sum "$d/MANIFEST" | cut -c1-64 > "$H/accepted/$1"
}
check() { if eval "$1"; then echo "ok: $1"; else echo "FAIL: $1"; exit 1; fi; }
link() { readlink "$H/$1" || :; }
A=sc25-1.0.0-1-aaaa; P=sc25-0.9.0-1-bbbb; OLD=sc25-0.8.0-1-cccc; ROOT=sc25-0.9.0-5-dddd
GOOD=sc25-1.0.0-2-eeee; BAD=sc25-1.0.0-3-bad-ffff
BASE=sc25-0.9.0-2-1111; VIEW=sc25-0.9.0-3-2222
LOWER=sc25-0.9.0-4-3333
for r in $A $P $OLD $ROOT $BASE $VIEW $LOWER; do mk $r; done
mkdir -p "$H/releases/$OLD.new"
ln -s releases/$A "$H/current"; ln -s releases/$A "$H/rollback"; ln -s releases/$P "$H/previous"
mkdir -p /tmp/run/superconsole25/view
printf "%s\n" "$BASE" > /tmp/run/superconsole25/view/base
printf "%s\n" "$VIEW" > /tmp/run/superconsole25/view/release
mkdir -p "$H/releases/$LOWER/stage" /data/overlay-upper /data/overlay-work /data/overlay-view
printf "%s\n" retained-library > "$H/releases/$LOWER/stage/runtime"
mount -t overlay overlay -o "lowerdir=$H/releases/$LOWER/stage,upperdir=/data/overlay-upper,workdir=/data/overlay-work" /data/overlay-view
mkdir -p /tmp/sc25-install-test-root; cp -R "$H/releases/$ROOT/." /tmp/sc25-install-test-root/
mount --bind /tmp/sc25-install-test-root "$H/releases/$ROOT"; mount -o remount,bind,ro "$H/releases/$ROOT"

"$H/releases/$A/bin/sc25-install.sh" /tmp/sc25-install-test-in $GOOD --activate
check "[ ! -e $H/releases/$OLD ] && [ ! -e $H/accepted/$OLD ] && [ ! -e $H/releases/$OLD.new ]"
check "[ -d $H/releases/$P ] && [ -d $H/releases/$ROOT ] && [ -d $H/releases/$A ]"
check "[ -d $H/releases/$BASE ] && [ -f $H/accepted/$BASE ] && [ -d $H/releases/$VIEW ] && [ -f $H/accepted/$VIEW ]"
check "[ -d $H/releases/$LOWER ] && [ -f $H/accepted/$LOWER ] && grep -qx retained-library /data/overlay-view/runtime"
check "[ \"\$(link current)\" = releases/$GOOD ] && [ \"\$(link previous)\" = releases/$A ]"
check "[ -s $H/accepted/$GOOD ]"

"$H/releases/$GOOD/bin/sc25-install.sh" /tmp/sc25-install-test-in $GOOD --activate > /data/out
check "grep -q \"already installed\" /data/out"
check "[ \"\$(link current)\" = releases/$GOOD ] && [ \"\$(link previous)\" = releases/$A ]"

: > /data/calls
if "$H/releases/$GOOD/bin/sc25-install.sh" /tmp/sc25-install-test-in $BAD --activate; then
	echo "FAIL: a release that does not start was accepted"; exit 1
fi
check "[ \"\$(link current)\" = releases/$GOOD ] && [ \"\$(link previous)\" = releases/$A ]"
check "[ ! -e $H/releases/$BAD ] && [ ! -e $H/accepted/$BAD ]"
check "[ \"\$(tail -1 /data/calls)\" = \"start $GOOD\" ]"
# Selection refused after the stop: the current release is started again.
mkdir /tmp/run/superconsole25/lock
: > /data/calls
! "$H/releases/$GOOD/bin/sc25-install.sh" /tmp/sc25-install-test-in $P --activate
rmdir /tmp/run/superconsole25/lock
check "[ \"\$(link current)\" = releases/$GOOD ] && [ \"\$(tail -1 /data/calls)\" = \"start $GOOD\" ]"
echo SC25_INSTALL_TEST_OK
' sh "$S"
