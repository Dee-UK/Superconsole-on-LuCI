#!/bin/sh
# Existing native common networking namespace fixture, narrowed to firewall4.
# Run as root in fresh mount/network/PID namespaces with a disposable extracted
# OpenWrt root, patched fw4.uc, patched 20-firewall and optionally the patched
# firewall init script and fw4 CLI for carrier and validation tests.
# No modem or physical interface is used.
set -eu
work=$1
root=$work/root
fixed=$2
fixed_hotplug=$3
[ "$$" = 1 ] && [ -r "$fixed" ] && [ -r "$fixed_hotplug" ] || exit 2
bus= net=
cleanup() {
 code=$?
 [ -z "$net" ] || kill "$net" 2>/dev/null || :
 [ -z "$bus" ] || kill "$bus" 2>/dev/null || :
 [ "$code" = 0 ] || cat "$work/netifd.log" >&2
}
trap cleanup EXIT
mount --make-rprivate /
mkdir -p "$root/proc" "$root/sys" "$root/dev" "$root/tmp/run/ubus" "$root/tmp/lock" "$root/tmp/etc" "$root/tmp/resolv.conf.d"
mount -t proc proc "$root/proc"
mount -t sysfs sysfs "$root/sys"
mount -t tmpfs tmpfs "$root/dev"
mknod -m 666 "$root/dev/null" c 1 3
mknod -m 444 "$root/dev/urandom" c 1 9
ip link set lo up
ip link add lan-test type dummy
ip link add cell-a type dummy
ip link add cell-b type dummy
ip link set cell-a up
ip link set cell-b up
cat > "$root/etc/config/network" <<'EOF'
config interface 'lan'
 option proto 'static'
 option device 'lan-test'
 option ipaddr '198.51.100.1'
 option netmask '255.255.255.0'
config interface 'wan'
 option proto 'cellular'
EOF
cat > "$root/etc/config/firewall" <<'EOF'
config defaults
 option input 'REJECT'
 option output 'ACCEPT'
 option forward 'REJECT'
 option flow_offloading '1'
 option flow_offloading_hw '0'
config zone
 option name 'lan'
 list network 'lan'
 option input 'ACCEPT'
 option output 'ACCEPT'
 option forward 'ACCEPT'
config zone
 option name 'wan'
 list network 'wan'
 option input 'REJECT'
 option output 'ACCEPT'
 option forward 'REJECT'
 option masq '1'
config forwarding
 option src 'lan'
 option dest 'wan'
EOF
rm -f "$root/usr/sbin/superconsole-radiod"
cat > "$root/usr/sbin/superconsole-radiod" <<'EOF'
#!/bin/sh
case "$1 $2" in
 'session up'|'session status')
 dev=$(cat /tmp/flowtable-device 2>/dev/null || echo cell-a)
 printf '{"ok":true,"version":1,"value":{"id":"sim:flowtable","state":"connected","interface":"%s","ipv4":{"address":"192.0.2.2","prefix_length":24},"dns":[]}}\n' "$dev"
 ;;
 'session down') echo '{"ok":true,"version":1,"value":{}}' ;;
 *) exit 1 ;;
esac
EOF
chmod 755 "$root/usr/sbin/superconsole-radiod"
run() { chroot "$root" "$@"; }
ubus() { run /bin/ubus -t 3 "$@"; }
chroot "$root" /sbin/ubusd > "$work/ubus.log" 2>&1 &
bus=$!
sleep 1
chroot "$root" /sbin/netifd > "$work/netifd.log" 2>&1 &
net=$!
for i in $(seq 1 20); do
 ubus call network.interface.wan status > "$work/status-before.json" 2>/dev/null || :
 grep -q '"up": true' "$work/status-before.json" && break
 sleep 1
done
grep -q '"up": true' "$work/status-before.json"
run /sbin/fw4 start > "$work/fw4-before.log" 2>&1
run /usr/sbin/nft -j list flowtable inet fw4 ft > "$work/flowtable-before.json"
python3 - "$work" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);s=json.loads((p/'status-before.json').read_text())
f=json.loads((p/'flowtable-before.json').read_text())
devs=next(x['flowtable']['dev'] for x in f['nftables'] if 'flowtable' in x)
print('baseline',{'l3_device':s.get('l3_device'),'device':s.get('device'),'flowtable_devices':devs})
assert s['l3_device']=='cell-a' and 'device' not in s
assert 'lan-test' in devs and 'cell-a' not in devs
PY
echo BASELINE_OMISSION_REPRODUCED
cp "$fixed" "$root/usr/share/ucode/fw4.uc"
cp "$fixed_hotplug" "$root/etc/hotplug.d/iface/20-firewall"
run /etc/init.d/firewall enable
run /etc/init.d/firewall enabled
run /sbin/fw4 reload > "$work/fw4-after.log" 2>&1
run /usr/sbin/nft -j list flowtable inet fw4 ft > "$work/flowtable-after.json"
check_devices() {
 python3 - "$work/$1" "$2" <<'PY'
import json,sys
f=json.load(open(sys.argv[1]))
devs=next(x['flowtable']['dev'] for x in f['nftables'] if 'flowtable' in x)
if isinstance(devs,str): devs=[devs]
expected=sys.argv[2].split(',')
assert sorted(devs)==sorted(expected),(devs,expected)
print('devices:',','.join(sorted(devs)))
PY
}
check_devices flowtable-after.json cell-a,lan-test

# Only emulate the hardware capability probes. Render through real fw4
# without installing a hardware flowtable on the dummy interfaces.
run /sbin/uci set 'firewall.@defaults[0].flow_offloading_hw=1'
mv "$root/usr/sbin/nft" "$root/usr/sbin/nft.real"
cat > "$root/usr/sbin/nft" <<'EOF'
#!/bin/sh
case "$*" in
 *fw4-hw-offload-test*)
  echo probe >> /tmp/probes
  case "$(cat /tmp/hw-mode)" in
   mixed) exit 0 ;;
   ethernet) case "$*" in *cell-*) exit 1 ;; *lan-test*) exit 0 ;; esac ;;
  esac
  exit 1 ;;
esac
if [ -f /tmp/installed-port ]; then
 case "$*" in
  'list flowtable inet fw4 ft') printf 'table inet fw4 { flowtable ft {\n flags offload\n } }\n'; exit 0 ;;
  '--terse --json list flowtables inet')
   printf '{"nftables":[{"flowtable":{"table":"fw4","name":"ft","dev":%s}}]}\n' "$(cat /tmp/installed-port)"
   exit 0 ;;
  '-c -f '*)
   cat > /tmp/validation
   exec /usr/sbin/nft.real -c -f /tmp/validation ;;
 esac
fi
exec /usr/sbin/nft.real "$@"
EOF
chmod 755 "$root/usr/sbin/nft"
mkdir -p "$root/usr/libexec/native-ppe"
helper=$root/usr/libexec/native-ppe/status
if [ -e "$helper" ]; then mv "$helper" "$work/original-status"; fi
cat > "$helper" <<'EOF'
#!/bin/sh
cat /tmp/ppe-state
EOF
chmod 755 "$helper"
probe() {
 echo "$1" > "$root/tmp/hw-mode"
 echo "$2" > "$root/tmp/ppe-state"
 # Render the apply path, without submitting the hardware table to nft.
 env ACTION=start chroot "$root" utpl -S /usr/share/firewall4/main.uc > "$work/printed"
 sed -n '/flowtable ft {/,/^[[:space:]]*}/p' "$work/printed" > "$work/ft"
 grep -q lan-test "$work/ft"
 if grep -q cell-a "$work/ft"; then cell=yes; else cell=no; fi
 if grep -q 'flags offload' "$work/ft"; then hw=yes; else hw=no; fi
 echo "probe $1 cell=$cell hw=$hw"
 [ "$cell,$hw" = "$3" ]
}
ready='{"engine":"native-ppe","ready":true,"state":"standby"}'
probe mixed '{}' yes,yes
probe ethernet "$ready" no,yes
probe ethernet '{"engine":"native-ppe","ready":true,"state":"fault"}' yes,no
probe ethernet malformed yes,no
probe none "$ready" yes,no
# The native preview must reuse exact installed membership. A real nft
# validation still runs, but neither pass may request a hardware binding.
if [ -n "${5:-}" ]; then
 cp "$5" "$root/sbin/fw4"
 echo ethernet > "$root/tmp/hw-mode"
 echo "$ready" > "$root/tmp/ppe-state"
 echo '"lan-test"' > "$root/tmp/installed-port"
 : > "$root/tmp/probes"
 run /sbin/fw4 print > "$work/preview"
 grep -q 'flags offload' "$work/preview"
 grep -q 'devices = { "lan-test" }' "$work/preview"
 run /sbin/fw4 check
 run /sbin/fw4 -q check
 sed '/flags offload;/d' "$work/preview" > "$work/expected"
 cmp "$work/expected" "$root/tmp/validation"
 # nft returns a scalar for one device and an array for multiple devices.
 echo '["lan-test","cell-a"]' > "$root/tmp/installed-port"
 run /sbin/fw4 print > "$work/multiple"
 grep -q 'flags offload' "$work/multiple"
 grep -q 'devices = { "cell-a", "lan-test" }' "$work/multiple"
 # A different installed member cannot authorize this candidate.
 echo '"lan-test2"' > "$root/tmp/installed-port"
 run /sbin/fw4 print > "$work/mismatch"
 ! grep -q 'flags offload' "$work/mismatch" || exit 1
 echo '"lan-test"' > "$root/tmp/installed-port"
 mkdir -p "$root/etc/nftables.d"
 echo 'invalid test directive' > "$root/etc/nftables.d/99-invalid-test.nft"
 if run /sbin/fw4 -q check; then exit 1; fi
 if run /sbin/fw4 -q restart; then exit 1; fi
 mv "$root/etc/nftables.d/99-invalid-test.nft" "$work/invalid"
 [ ! -s "$root/tmp/probes" ]
 mv "$root/tmp/installed-port" "$work/installed-port"
 echo 'PASS: native print, nft validation, changed port and rejected restart without hardware probes'
fi
mv "$helper" "$work/test-status"
probe ethernet "$ready" yes,no
# Without the native adapter keep upstream hardware detection in print.
echo mixed > "$root/tmp/hw-mode"
: > "$root/tmp/probes"
run /sbin/fw4 print > "$work/upstream"
grep -q 'flags offload' "$work/upstream"
grep -q probe "$root/tmp/probes"
if [ -e "$work/original-status" ]; then mv "$work/original-status" "$helper"; fi
mv "$root/usr/sbin/nft.real" "$root/usr/sbin/nft"
run /sbin/uci revert 'firewall.@defaults[0].flow_offloading_hw'

# A normal modem-session replacement changes the returned interface, without
# saving that discovered name in network or firewall configuration.
ubus call network.interface.wan down >/dev/null
for i in $(seq 1 15); do
 ubus call network.interface.wan status > "$work/status-down.json"
 grep -q '"up": false' "$work/status-down.json" && break
 sleep 1
done
# Exercise the actual packaged ifdown handler, rather than manually reloading
# and accidentally hiding the missing native event handling.
env ACTION=ifdown INTERFACE=wan DEVICE=cell-a chroot "$root" /bin/sh \
 /etc/hotplug.d/iface/20-firewall > "$work/fw4-down.log" 2>&1
run /usr/sbin/nft -j list flowtable inet fw4 ft > "$work/flowtable-down.json"
check_devices flowtable-down.json lan-test
echo cell-b > "$root/tmp/flowtable-device"
ubus call network.interface.wan up >/dev/null
for i in $(seq 1 15); do
 ubus call network.interface.wan status > "$work/status-replaced.json"
 grep -q '"l3_device": "cell-b"' "$work/status-replaced.json" && break
 sleep 1
done
grep -q '"l3_device": "cell-b"' "$work/status-replaced.json"
run /sbin/fw4 reload > "$work/fw4-replaced.log" 2>&1
run /usr/sbin/nft -j list flowtable inet fw4 ft > "$work/flowtable-replaced.json"
check_devices flowtable-replaced.json cell-b,lan-test

# Preserve an explicit physical parent when the protocol has a different L3
# device. This fixture protocol performs no modem operation.
ubus call network.interface.wan down >/dev/null
cat > "$root/lib/netifd/proto/teststack.sh" <<'EOF'
#!/bin/sh
. /lib/functions.sh
. ../netifd-proto.sh
init_proto "$@"
proto_teststack_init_config() { available=1; }
proto_teststack_setup() {
 proto_init_update cell-a 1
 proto_add_ipv4_address 192.0.2.2 24
 proto_send_update "$1"
}
proto_teststack_teardown() {
 proto_init_update '*' 0
 proto_send_update "$1"
}
add_protocol teststack
EOF
chmod 755 "$root/lib/netifd/proto/teststack.sh"
run /sbin/uci set network.wan.proto=teststack
run /sbin/uci set network.wan.device=cell-b
run /sbin/uci commit network
kill "$net"
wait "$net" 2>/dev/null || :
chroot "$root" /sbin/netifd > "$work/netifd-parent.log" 2>&1 &
net=$!
for i in $(seq 1 20); do
 ubus call network.interface.wan status > "$work/status-parent.json" 2>/dev/null || :
 grep -q '"l3_device": "cell-a"' "$work/status-parent.json" && break
 sleep 1
done
grep -q '"device": "cell-b"' "$work/status-parent.json"
grep -q '"l3_device": "cell-a"' "$work/status-parent.json"
run /sbin/fw4 restart > "$work/fw4-parent.log" 2>&1
run /usr/sbin/nft -j list flowtable inet fw4 ft > "$work/flowtable-parent.json"
check_devices flowtable-parent.json cell-b,lan-test
echo 'PASS: native netifd + firewall4; missing dynamic interface reproduced, L3 fallback, packaged ifdown reload, replacement and explicit-parent preference verified; no hardware offload claim'

# Optional fourth input is the packaged firewall init script. Use real
# rc.common/procd helpers with synthetic port state in this disposable root.
[ -n "${4:-}" ] || exit 0
cp "$4" "$root/etc/init.d/firewall"
mkdir -p "$work/ports/lan-test/device"
mount --bind "$work/ports" "$root/sys/class/net"
echo 1 > "$work/ports/lan-test/carrier"
cp "$work/test-status" "$helper"
for tool in sbin/fw4 sbin/ubus usr/sbin/ethtool usr/sbin/nft; do
 if [ -e "$root/$tool" ]; then mv "$root/$tool" "$root/$tool.real"; fi
 echo '#!/bin/sh' > "$root/$tool"
 chmod +x "$root/$tool"
done
echo 'echo "$@" >> /tmp/fw-actions' >> "$root/sbin/fw4"
echo 'cat /tmp/ready' >> "$root/usr/sbin/ethtool"
echo 'cat /tmp/table' >> "$root/usr/sbin/nft"
echo 'native_ppe_ready: 1' > "$root/tmp/ready"
echo 'devices = { "lan-test" }; flags offload' > "$root/tmp/table"
env PROCD_DEBUG=1 chroot "$root" /etc/init.d/firewall boot 2> "$work/triggers.json"
python3 - "$work/triggers.json" <<'PY'
import json, sys
service = json.load(open(sys.argv[1]))
assert service['instances']['ppe']['watch'] == ['network.device']
assert ['link_up', ['if', ['eq', 'name', 'lan-test'],
        ['run_script', '/etc/init.d/firewall', 'ppe_link_up', 'lan-test']], 1500] in service['triggers']
PY
trigger() { run /etc/init.d/firewall ppe_link_up lan-test; }
trigger
grep -qx -- '-q reload' "$root/tmp/fw-actions"
echo 0 > "$work/ports/lan-test/carrier"
trigger
echo 1 > "$work/ports/lan-test/carrier"
echo 'devices = { "lan-test" }' > "$root/tmp/table"
trigger
echo 'devices = { "lan-test2" }; flags offload' > "$root/tmp/table"
trigger
echo 'devices = { "lan-test" }; flags offload' > "$root/tmp/table"
echo 'native_ppe_ready: 0' > "$root/tmp/ready"
trigger
[ "$(grep -c reload "$root/tmp/fw-actions")" = 1 ]
echo 'PASS: carrier trigger registration and guarded hardware reload'
