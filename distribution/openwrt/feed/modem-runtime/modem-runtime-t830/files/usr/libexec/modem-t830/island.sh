# Sourced by the T830 adapters: runs one program in the runtime root, inside the
# supervisor's private mount namespace. Refuses unless the runtime is READY and the
# recorded namespace still belongs to the live supervisor (guards against PID reuse).
#
#   island_exec PROGRAM [ARG...]   (replaces the calling shell)

RT=${T830_RT:-/var/run/modem-t830}
T830_CONF=${T830_CONF:-/usr/share/modem-runtime/t830-runtime.conf}
[ -r "$T830_CONF" ] && . "$T830_CONF"

island_ready() {
	local p ns
	[ -n "$T830_ROOT" ] || { echo "no board T830 runtime declaration" >&2; return 1; }
	[ -f "$RT/ready" ] || { echo "modem runtime not ready" >&2; return 1; }
	p=$(cat "$RT/supervisor.pid" 2>/dev/null)
	ns=$(cat "$RT/mntns" 2>/dev/null)
	[ -n "$p" ] && [ -n "$ns" ] && [ "$(readlink "/proc/$p/ns/mnt" 2>/dev/null)" = "$ns" ] ||
		{ echo "modem runtime namespace unavailable" >&2; return 1; }
	ISLAND_PID=$p
}

island_exec() {
	island_ready || exit 1
	exec env -i PATH=/usr/bin:/bin LD_LIBRARY_PATH=/usr/lib:/lib \
		/usr/bin/nsenter "--mount=/proc/$ISLAND_PID/ns/mnt" -- /usr/sbin/chroot "$T830_ROOT" "$@"
}
