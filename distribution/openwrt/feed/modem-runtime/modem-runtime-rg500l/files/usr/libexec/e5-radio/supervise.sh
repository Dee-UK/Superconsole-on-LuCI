# Functions used by the existing, single RG500L supervisor. No service or retry
# owner is introduced here. The caller supplies RT, children, state and stop_all.

supervisor_exit() {
	result=$?
	[ "$result" != 0 ] || return 0
	rm -f "$RT/ready"
	# Early preflight errors can precede the definition of stop_all.
	if command -v stop_all >/dev/null 2>&1; then stop_all || true; fi
	# Keep the specific recorded child/refusal fault rather than replacing it.
	if [ "$reported_fault" = 0 ]; then
		/usr/sbin/superconsole-radiod runtime-mark "$RT/lifecycle.json" fault supervisor_exit || true
	fi
}

check_children() {
	for p in $children; do
		if ! kill -0 "$p" 2>/dev/null; then
			rm -f "$RT/ready"
			state "child $p exited; stopping radio stack" || true
			# The EXIT handler stops every remaining child. Never continue the
			# READY wait or publish readiness with a missing filesystem service.
			exit 1
		fi
	done
}
