#!/bin/sh
set -eu
D=/tmp/mc7510-cellscan-controlled
for p in $(pidof zte_topsw_nwinfo 2>/dev/null || true); do
    if grep -Fq /tmp/libcellscan_controlled.so /proc/$p/maps 2>/dev/null; then kill "$p" 2>/dev/null || true; fi
done
rm -f "$D/arm" "$D/cancel"
sleep 1
pidof zte_topsw_nwinfo >/dev/null 2>&1 || /etc/init.d/zte_topsw_nwinfo start
i=0; while ! pidof zte_topsw_nwinfo >/dev/null 2>&1; do i=$((i+1)); test "$i" -lt 15; sleep 1; done
for p in $(pidof zte_topsw_nwinfo); do ! grep -q libcellscan /proc/$p/maps; done
echo stock_restored
