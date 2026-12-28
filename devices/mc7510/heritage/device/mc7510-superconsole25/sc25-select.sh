#!/bin/sh
# Select an installed (accepted) release as current, or return to the previous one:
#   sc25-select.sh RELEASE-ID | previous
# Never starts or stops services. Private OW25 BusyBox mv -T replaces the
# pointer itself, rather than moving into its target directory. Safe to retry:
# stale .new links are removed before the final atomic replacement.
set -eu
RELEASE=$(cd "$(dirname "$0")/.." && pwd -P)
H=${SC25_HOME:-/data/superconsole-mc7510}
RUN=${SC25_RUN:-/tmp/run/superconsole25}
TOOLS=${SC25_TOOLS:-$RELEASE/tools/bin}
die() { echo "sc25-select: $*" >&2; exit 1; }
ID=${1:-}
[ -n "$ID" ] || die "release ID or 'previous' required"
for pending in /data/superconsole-mc7510-network/state/pending.json /data/superconsole-mc7510-network/state/restore.json /data/superconsole-mc7510/local/tls/transaction.json;do
 [ ! -e "$pending" ] || die "finish native configuration recovery before selecting an application"
done
if [ "$ID" = previous ]; then
	[ -L "$H/previous" ] || die "no previous release"
	ID=$(basename "$(readlink "$H/previous")")
fi
case "$ID" in sc25-[0-9]*-[0-9a-f]*) ;; *) die "invalid release ID" ;; esac
case "$ID" in *[!a-zA-Z0-9.-]*) die "invalid release ID" ;; esac
( umask 077; mkdir -p "$RUN" )
mkdir "$RUN/lock" 2>/dev/null || die "the service or a run is active ($RUN/lock); stop it first"
trap 'rmdir "$RUN/lock"' EXIT
# The network part of the view keeps running across a selection; the
# application must be stopped (the lock above) and not left serving.
[ ! -e "$RUN/ready" ] || die "the application is still serving ($RUN/ready); stop it first"
R=$H/releases/$ID
[ -d "$R" ] || die "no release $ID"
[ -x "$R/bin/sc25-service.sh" ] || die "release $ID predates the service"
[ -f "$H/accepted/$ID" ] || die "release $ID has not been accepted"
[ "$(cat "$H/accepted/$ID")" = "$(sha256sum "$R/MANIFEST" | cut -c1-64)" ] || die "acceptance record does not match release $ID"

# swap NAME TARGET: atomically point $H/NAME at TARGET.
swap() {
	rm -f "$H/$1.new"
	ln -s "$2" "$H/$1.new"
	"$TOOLS/mv" -fT "$H/$1.new" "$H/$1"
}
old=$(readlink "$H/current" 2>/dev/null || true)
[ "$old" != "releases/$ID" ] || { echo "$ID already selected"; exit 0; }
[ -z "$old" ] || swap previous "$old"
swap current "releases/$ID"
# The first accepted release stays as the initial rollback baseline.
[ -L "$H/rollback" ] || swap rollback "releases/$ID"
echo "Selected $ID (on demand only); previous=${old#releases/}"
