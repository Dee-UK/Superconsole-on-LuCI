# Runs only on the precisely matched initial A image. No stock mount,
# slot selection, NAND operation or stock SSH configuration change.
[ "$active:$kernel" = a:6.18.44-sc-mt6890.5 ] || fail 'OpenWrt A required'
records a
match /dev/ubi0_0 "$rom"
base=/usr/lib/e5-modem/e5-modem-compat/bin
[ "$(readlink -f "$base")" = "$base" ] || fail 'invalid modem runtime path'
[ -x /etc/init.d/e5-radio ] || fail 'missing radio supervisor'
[ -f /etc/config/e5radio ] && [ ! -L /etc/config/e5radio ] || fail 'missing radio settings'
case "$(uci -q get e5radio.main.enabled)" in
    0) enabled=no ;;
    1) enabled=yes ;;
    *) fail 'unexpected radio configuration' ;;
esac
for name in atcid ql_ril_service; do
    path=$base/$name
    [ ! -L "$path" ] || fail 'unexpected executable link'
    case "$name" in atcid) want=$atcid ;; ql_ril_service) want=$ril ;; esac
    if [ -e "$path" ]; then
        [ -f "$path" ] && [ -x "$path" ] || fail 'invalid installed program'
        match "$path" "$want"
    else
        [ "$enabled" = no ] || fail 'enabled radio missing files'
    fi
done
if [ "$action" = check ]; then echo 'A VERIFIED'; exit 0; fi
[ "$action" = finish ] || fail 'unknown finish operation'
verify_uploads
if [ "$enabled" = no ]; then
    mkdir /tmp/e5-install.lock || fail 'busy'
    tmp=
    trap 'if [ -n "$tmp" ]; then rm -f "$tmp"; fi; rmdir /tmp/e5-install.lock' EXIT
    [ -z "$(uci -q changes e5radio)" ] || fail 'uncommitted radio settings'
    for name in atcid ql_ril_service; do
        [ ! -e "$base/$name" ] || continue
        tmp=$(mktemp "$base/.provision.XXXXXX")
        cp "$name" "$tmp"
        chmod 755 "$tmp"
        cmp "$name" "$tmp"
        mv "$tmp" "$base/$name"
        tmp=
    done
    sync
    match "$base/atcid" "$atcid"
    match "$base/ql_ril_service" "$ril"
    uci set e5radio.main.enabled=1
    uci commit e5radio
    sync
    /etc/init.d/e5-radio start
fi
echo 'RADIO PROVISIONED'
