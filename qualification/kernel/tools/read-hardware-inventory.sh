#!/bin/sh
# Generic read-only Linux router inventory. Stream output to a private evidence file.
# Never opens watchdog/input/tty devices, exports GPIOs, writes sysfs, or runs modem commands.
# Identity/MAC values are intentionally private evidence, not a public capability manifest.
set -u
printf 'SC_KERNEL_HARDWARE_INVENTORY\t1\n'
emit() {
 [ -r "$2" ] || return 0
 if value=$(head -c 8192 "$2" 2>/dev/null); then
  printf '%s\t%s\t' "$1" "$2"
  printf '%s' "$value" | tr '\000\n\t' '   '
  printf '\n'
 else printf '%s\t%s\t<unavailable>\n' "$1" "$2"; fi
}
link() { [ -e "$2" ] || return 0; printf '%s\t%s\t%s\n' "$1" "$2" "$(readlink -f "$2")"; }
printf 'kernel\trelease\t%s\n' "$(uname -r)"
for f in model compatible; do emit board "/proc/device-tree/$f"; done
for f in family machine revision soc_id serial_number; do emit identity "/sys/devices/soc0/$f"; done
for c in /sys/class/leds/*; do
 [ -e "$c" ] || continue
 for f in brightness max_brightness trigger multi_index multi_intensity; do emit led "$c/$f"; done
 link led-dt "$c/device/of_node"
done
for c in /sys/class/backlight/* /sys/class/graphics/fb* /sys/class/lcd/*; do
 [ -e "$c" ] || continue
 for f in name type brightness max_brightness modes; do emit display "$c/$f"; done
 link display-dt "$c/device/of_node"
done
for c in /sys/class/input/input*; do
 [ -e "$c" ] || continue
 for f in name phys capabilities/ev capabilities/key; do emit input "$c/$f"; done
 link input-dt "$c/device/of_node"
done
for c in /sys/class/gpio/gpiochip*; do
 [ -e "$c" ] || continue
 for f in base ngpio label; do emit gpio "$c/$f"; done
 link gpio-dt "$c/device/of_node"
done
for c in /sys/class/pwm/pwmchip*; do
 [ -e "$c" ] || continue
 emit pwm "$c/npwm";link pwm-dt "$c/device/of_node"
done
for c in /sys/class/hwmon/hwmon*; do
 [ -e "$c" ] || continue
 for f in "$c/name" "$c"/temp*_input "$c"/temp*_label "$c"/fan*_input "$c"/pwm[0-9]; do emit hwmon "$f"; done
 link hwmon-dt "$c/device/of_node"
done
for c in /sys/class/thermal/thermal_zone*; do
 [ -e "$c" ] || continue
 for f in "$c/type" "$c/temp" "$c/policy" "$c/mode" "$c"/trip_point_*_temp "$c"/trip_point_*_type "$c"/trip_point_*_hyst; do emit thermal "$f"; done
 link thermal-dt "$c/device/of_node"
done
for c in /sys/class/thermal/cooling_device*; do
 [ -e "$c" ] || continue
 for f in type max_state cur_state; do emit cooling "$c/$f"; done
 link cooling-dt "$c/device/of_node"
done
for c in /sys/class/watchdog/watchdog*; do
 [ -e "$c" ] || continue
 for f in identity state nowayout bootstatus timeout; do emit watchdog "$c/$f"; done
 link watchdog-dt "$c/device/of_node"
done
for f in state mem_sleep; do emit power "/sys/power/$f"; done
for c in /sys/class/regulator/regulator*; do
 [ -e "$c" ] || continue
 for f in name type state num_users microvolts; do emit regulator "$c/$f"; done
 link regulator-dt "$c/device/of_node"
done
for c in /sys/class/power_supply/*; do
 [ -e "$c" ] || continue
 for f in type present online; do emit power-supply "$c/$f"; done
 link power-supply-dt "$c/device/of_node"
done
for c in /sys/bus/usb/devices/*; do
 [ -e "$c" ] || continue
 for f in idVendor idProduct manufacturer product speed bDeviceClass; do emit usb "$c/$f"; done
 link usb-driver "$c/driver"
done
for c in /sys/class/udc/*; do
 [ -e "$c" ] || continue
 for f in state current_speed maximum_speed; do emit usb-gadget "$c/$f"; done
 link usb-gadget-dt "$c/device/of_node"
done
emit console /sys/class/tty/console/active
for c in /sys/class/net/*; do
 [ -e "$c" ] || continue
 for f in address addr_assign_type addr_len type operstate; do emit mac-private "$c/$f"; done
 link net-driver "$c/device/driver"
done
for c in /sys/bus/nvmem/devices/*; do
 [ -e "$c" ] || continue
 link nvmem-dt "$c/of_node"
 if [ -r "$c/nvmem" ]; then printf 'nvmem\t%s\tprovider present; contents not read\n' "$c/nvmem"; fi
done
if [ -r /proc/crypto ]; then
 awk '/^(name|driver|module|type|async)[ \t]*:/ {printf "crypto\t/proc/crypto\t%s\n",$0}' /proc/crypto
fi
for c in /sys/bus/platform/devices/*; do
 [ -e "$c/driver" ] || continue
 link platform-driver "$c/driver"
done
for c in /sys/bus/spi/devices/*; do
 [ -e "$c" ] || continue
 emit spi "$c/modalias";link spi-driver "$c/driver";link spi-dt "$c/of_node"
done
for c in /sys/class/rtc/rtc*; do
 [ -e "$c" ] || continue
 emit rtc "$c/name";emit rtc "$c/hctosys"
done
emit entropy /sys/class/misc/hw_random/rng_available
emit entropy /sys/class/misc/hw_random/rng_current
printf 'SC_KERNEL_HARDWARE_INVENTORY_END\t1\n'
