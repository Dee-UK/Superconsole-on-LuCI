#!/bin/sh
# Run this SELECTED, trusted installer, never an incoming script or executable.
# The signed install is the authenticity gate (ADR-0027), so an installed release
# is recorded as selectable. Without --activate, installing changes nothing that
# runs. With --activate the service is stopped (sc25-service.sh stop returns only
# once the supervisor has exited and released its lock), the release is selected
# and started; if it does not start, the previous release is selected and started
# again and the release is removed. A release already installed is only activated.
set -eu
[ "$(id -u)" = 0 ]
R=$(cd "$(dirname "$0")/.." && pwd -P)
H=/data/superconsole-mc7510
[ "$R" = "$(readlink -f "$H/current")" ]
case "$#:${3:-}" in
2:|3:--activate) ;;
*) echo 'usage: selected/bin/sc25-install.sh PRIVATE-INCOMING-DIR RELEASE-ID [--activate]' >&2; exit 2 ;;
esac
# Space for the new release: remove releases nothing selects or binds any more
# (not current, previous or rollback, not the root's own read-only release, not
# the releases the running network view is made from, nor this one), with their acceptance records and any interrupted install.
tidy() {
	local keep r marker release
	# The selected app can change while the overlay still uses an older base.
	# Normalize all pins together, including the view markers on separate lines.
	keep=" $(
		{
			for l in current previous rollback; do readlink "$H/$l" || :; done
			for marker in /ow25/consolidated/APP /tmp/run/superconsole25/view/base /tmp/run/superconsole25/view/release; do
				release=$(cat "$marker" 2>/dev/null) || continue
				printf '%s\n' "$release"
			done
			printf '%s\n' "$1"
		} | sed 's|^releases/||' | tr '\n' ' '
	) "
	for r in "$H"/releases/*; do
		[ -e "$r" ] || continue
		case "$keep" in *" ${r##*/} "*) continue ;; esac
		! awk -v p="$r" '
			$2 == p { mounted = 1 }
			$3 == "overlay" {
				count = split($4, options, ",")
				for (i = 1; i <= count; i++)
					if (options[i] == "lowerdir=" p "/stage") mounted = 1
			}
			END { exit !mounted }
		' /proc/mounts || continue
		rm -rf "$r" "$H/accepted/${r##*/}"
	done
}
# A release already installed and accepted is not installed again.
if [ -d "$H/releases/$2" ] && [ -s "$H/accepted/$2" ]; then
	echo "$2 is already installed"
else
	tidy "$2"
	"$R/bin/release-tool" -install-bundle "$1" -release "$2"
	mkdir -p "$H/accepted"
	sha256sum "$H/releases/$2/MANIFEST" | cut -c1-64 > "$H/accepted/$2.new"
	mv "$H/accepted/$2.new" "$H/accepted/$2"
	sync
fi
[ "${3:-}" = --activate ] || exit 0
before=$(readlink "$H/previous" || :)
"$R/bin/sc25-service.sh" stop || { "$R/bin/sc25-service.sh" start; exit 1; }
"$R/bin/sc25-select.sh" "$2" || { "$R/bin/sc25-service.sh" start; exit 1; }
if ! "$H/releases/$2/bin/sc25-service.sh" start; then
	echo "release $2 did not start; returning to the previous release" >&2
	"$H/releases/$2/bin/sc25-service.sh" stop || :
	"$H/releases/$2/bin/sc25-select.sh" previous
	"$R/bin/sc25-service.sh" start
	# A release that did not start is not kept selectable; its build archive keeps it.
	if [ -n "$before" ] && [ "$before" != "releases/$2" ]; then
		ln -sfn "$before" "$H/previous"
	else
		rm -f "$H/previous"
	fi
	[ "$(readlink "$H/rollback" || :)" = "releases/$2" ] || [ "$(cat /tmp/run/superconsole25/view/base 2>/dev/null)" = "$2" ] ||
		rm -rf "$H/releases/$2" "$H/accepted/$2"
	exit 1
fi
