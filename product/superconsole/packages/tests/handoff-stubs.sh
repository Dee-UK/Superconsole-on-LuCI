# Sourced by test_handoff_component.py after scpassthrough.sh (INCLUDE_ONLY).
# Stubs record calls; nothing on the host is changed outside $TEST_ROOT.
CALLS="$TEST_ROOT/calls"; : > "$CALLS"
STATE="$TEST_ROOT/state"; SC_HANDOFF="$STATE/handoff"
mkdir -p "$STATE"
MAC=$(printf '02:%s:%s:%s:%s:01' 00 00 00 00)

command -v flock >/dev/null || flock() { :; }
logger() { shift 2; printf 'log %s\n' "$*" >> "$CALLS"; }
fw4() { printf 'fw4 %s\n' "$*" >> "$CALLS"; }
ip() { printf 'ip %s\n' "$*" >> "$CALLS"; }
# Check mode accepts the broadcast rewrite only when NFT_PAYLOAD=1, standing in
# for a kernel without the needed expression.
nft() {
	printf 'nft %s\n' "$*" >> "$CALLS"
	[ "$1" = -c ] || return 1
	! grep -q 'ether daddr set' "$3" || [ "$NFT_PAYLOAD" = 1 ]
}

cat > "$TEST_ROOT/radiod" <<'EOF'
#!/bin/sh
printf 'radiod %s\n' "$*" >> "$TEST_ROOT/calls"
[ -n "$DOWN_ERROR" ] || exit 0
printf '{"ok":false,"version":1,"error":{"code":"%s"}}\n' "$DOWN_ERROR"
exit 1
EOF
chmod +x "$TEST_ROOT/radiod"
RADIOD="$TEST_ROOT/radiod"
export TEST_ROOT

# Minimal jshn stand-in: only the error-code lookup the release performs.
json_load() { J=$1; }
json_select() { :; }
json_get_var() {
	local v
	v=$(printf '%s' "$J" | sed -n 's/.*"code":"\([^"]*\)".*/\1/p')
	eval "$1=\$v"
	[ -n "$v" ]
}

# Handoff state as an IPv4 handoff of interface wan leaves it.
stale() {
	mkdir -p "$SC_HANDOFF"
	echo wan > "$SC_HANDOFF/interface"
	echo t830:cid1 > "$SC_HANDOFF/session"
	for f in input forward srcnat dstnat bridge; do echo rule > "$SC_HANDOFF/$f.nft"; done
}
