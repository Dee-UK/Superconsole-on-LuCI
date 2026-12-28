#!/bin/sh
set -eu
D=/tmp/mc7510-cellscan-controlled
SP=$(pidof zte_topsw_nwinfo); set -- $SP; test "$#" -eq 1
! grep -q libcellscan /proc/$SP/maps
cp /proc/$SP/environ "$D/stock.environ"
cp /proc/$SP/cmdline "$D/stock.cmdline"
/etc/init.d/zte_topsw_nwinfo stop
i=0; while pidof zte_topsw_nwinfo >/dev/null 2>&1; do i=$((i+1)); test "$i" -lt 30; sleep 1; done
set --
while IFS= read -r -d '' e; do case "$e" in LD_PRELOAD=*) continue;; esac; set -- "$@" "$e"; done < "$D/stock.environ"
exec env -i "$@" LD_PRELOAD=/tmp/libcellscan_controlled.so /usr/bin/zte_topsw_nwinfo
