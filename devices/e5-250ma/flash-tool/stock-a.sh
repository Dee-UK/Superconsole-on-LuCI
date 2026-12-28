# Stock A can only prepare access to B. No A firmware write is allowed here.
stock_a() {
    match /dev/mtd27ro "$stock"
    [ "$mode" = install ] || fail 'use the installer to prepare stock B first'
    for tool in ubiattach ubidetach mount umount dropbearkey tar cmp mktemp pidof; do
        command -v "$tool" >/dev/null || fail "missing $tool"
    done
    [ -w /dev/ubi_ctrl ] || fail 'no UBI access'
    match /rom/etc/config/dropbear c27ea59436fc44049f71aa4fc5db75ca3245a95edbfb3bc58faf37a924692df8
    idle 42 b a
    if [ "$action" = check ]; then echo 'PREPARE b'; exit 0; fi
    [ "$action" = prepare ] || fail 'only preparation permitted from stock A'
    mkdir /tmp/e5-install.lock || fail 'another transaction or previous interruption'
    mounted=no attached=no
    trap cleanup EXIT
    dir=$(mktemp -d /tmp/e5-stock.XXXXXX)
    cd "$dir"
    mnt=$dir/b
    mkdir b
    ubiattach /dev/ubi_ctrl -m 42 -d 3 >/dev/null
    attached=yes
    attr /sys/class/ubi/ubi3/mtd_num 42
    attr /sys/class/ubi/ubi3_0/name rootfs
    attr /sys/class/ubi/ubi3_1/name rootfs_data
    attr /sys/class/ubi/ubi3_1/type dynamic
    stock_rom /dev/ubi3_0

    # Use the stock NAND restore mechanism for both new and existing UBIFS.
    mount -t ubifs /dev/ubi3_1 "$mnt"
    mounted=yes
    space "$mnt" 11264
    for path in b/upper b/upper/etc b/upper/etc/init.d b/upper/etc/config b/upper/etc/dropbear b/upper/etc/rc.d; do
        [ ! -L "$path" ] || fail 'unexpected overlay link'
        [ ! -e "$path" ] || [ -d "$path" ] || fail 'invalid overlay directory'
    done
    for path in b/.sc-b-new b/sysupgrade.tgz b/upper/sysupgrade.tgz b/upper/etc/dropbear/sc-b-host b/upper/etc/init.d/dropbear; do
        [ ! -e "$path" ] && [ ! -L "$path" ] || fail 'pending restore or modified SSH service'
    done
    service=b/upper/etc/rc.d/S19dropbear
    if [ -e "$service" ] || [ -L "$service" ]; then
        [ "$(readlink "$service")" = ../init.d/dropbear ] || fail 'stock B SSH disabled'
    fi
    mkdir -p etc/config etc/dropbear
    cfg=etc/config/dropbear
    keys=etc/dropbear/authorized_keys
    for path in "$cfg" "$keys"; do
        [ ! -L "b/upper/$path" ] || fail "unexpected link at $path"
        if [ -e "b/upper/$path" ]; then
            [ -f "b/upper/$path" ] || fail "unexpected $path"
            cp "b/upper/$path" "$path"
        fi
    done
    if [ ! -f "$cfg" ]; then cp /rom/etc/config/dropbear "$cfg"; fi
    grep -Eq '^[[:space:]]*config[[:space:]]+.*dropbear' "$cfg" || fail 'unknown B SSH config'
    if grep -Eq '22222|superconsole_b' "$cfg"; then fail 'stock B SSH port or section already configured'; fi
    cat >> "$cfg" <<'CONFIG'

config dropbear 'superconsole_b'
    option enable '1'
    option Interface 'lan'
    option Port '22222'
    option RootLogin '1'
    option PasswordAuth 'off'
    option RootPasswordAuth 'off'
    option mdns '0'
    list keyfile '/etc/dropbear/sc-b-host'
CONFIG
    printf '\nssh-ed25519 %s E5-stock-B-owner\n' "$owner" >> "$keys"
    chmod 600 "$cfg" "$keys"
    dropbearkey -t ed25519 -f etc/dropbear/sc-b-host >/dev/null
    pub=$(dropbearkey -y -f etc/dropbear/sc-b-host | awk '$1=="ssh-ed25519"{print $2}')
    [ "${#pub}" -eq 68 ] || fail 'B host identity unavailable'
    tar czf settings.tgz "$cfg" "$keys" etc/dropbear/sc-b-host
    records a
    cp settings.tgz b/.sc-b-new
    mv b/.sc-b-new b/sysupgrade.tgz
    sync
    umount "$mnt"
    mounted=no
    mount -r -t ubifs /dev/ubi3_1 "$mnt"
    mounted=yes
    cmp settings.tgz b/sysupgrade.tgz || fail 'B settings readback'
    umount "$mnt"
    mounted=no
    ubidetach -d 3 >/dev/null
    attached=no
    rm -f settings.tgz "$cfg" "$keys" etc/dropbear/sc-b-host
    rmdir b etc/config etc/dropbear etc
    cd /
    rmdir "$dir"
    idle 42 b a
    /sbin/quec_bootctrl -F
    sync
    records b
    echo "STOCK-B $pub"
    exit 0
}
