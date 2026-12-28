# A-only installation from confirmed stock B. The generator supplies the
# shared geometry, hash, idle and boot record checks and the tested A writer.
wired_admit() {
    [ "$active:$kernel:$target" = b:5.4.238:a ] || fail 'start from stock B with working recovery SSH'
    idle
    match /dev/mtd27ro "$stock"
    for x in ubiformat ubiattach ubidetach mount umount mtd cmp gzip tar mktemp; do
        command -v "$x" >/dev/null || fail "missing $x"
    done
    [ -w /dev/mtd29 ] && [ -w /dev/mtd27 ] && [ -w /dev/ubi_ctrl ] || fail 'NAND unavailable'
    [ ! -e /tmp/e5-install.lock ] || fail 'previous operation not cleared'
    [ "$(df -k /tmp | awk 'END{print $(NF-2)}')" -ge "$1" ] || fail 'insufficient staging space'
    [ ! -e /etc/openwrt-return ] && [ ! -e /etc/init.d/openwrt-return ] || fail 'existing stock return adapter'
    match /etc/web/conf/app.conf e4bf545245f6b8ee9fdb0a39aa80e8ec9906adfc1a12f7a326f40cbb773bf139
    match /etc/web/views/index.html 020785d63679cee005bd79ce85d072dddea38223cc097d13d2b01f38349bb2f2
    keygen=$(PATH=/usr/local/sbin:$PATH command -v dropbearkey) || fail 'stock key generator unavailable'
    match "$keygen" b16c51435daf7c04e6efe509808024d197c7d7f792bc0ebf0cc405b69fee8e4c
}
# The stock key generator keeps the new host private key inside the E5.
wire_keys() {
    mkdir config
    (cd config
     tar xzf ../settings.tgz
     mkdir -p etc/dropbear
     cp ../owner.pub etc/dropbear/authorized_keys
     chmod 600 etc/dropbear/authorized_keys
     k=etc/dropbear/dropbear_ed25519_host_key
     "$keygen" -t ed25519 -f "$k" >/dev/null
     chmod 600 "$k"
     pub=$("$keygen" -y -f "$k" |awk '$1=="ssh-ed25519"{print $2}')
     [ "${#pub}" = 68 ] || fail 'missing A host key'
     tar czf ../sysupgrade.tgz etc/shadow etc/config/boot_success "$k" etc/dropbear/authorized_keys
     gzip -t ../sysupgrade.tgz
     echo "AKEY $pub")
}
check_a() {
    idle
    match /dev/mtd27ro "$product"
    ubiattach /dev/ubi_ctrl -m 29 -d 3 >/dev/null
    attached=yes
    attr /sys/class/ubi/ubi3/mtd_num 29
    attr /sys/class/ubi/ubi3_0/name rootfs
    attr /sys/class/ubi/ubi3_0/type static
    match /dev/ubi3_0 "$rom"
    ubidetach -d 3 >/dev/null
    attached=no
}
main() {
    identify
    if [ "$action" = restart ]; then
        [ "$target" = "$expected" ] || fail 'slot changed'
        records "$target"
        sync
        echo RESTART
        reboot
        exit
    fi
    records "$active"
    case "$mode:$active:$kernel" in
      install:b:5.4.238)
        if [ "$action" = check ]; then wired_admit 73728; else wired_admit 12288; fi ;;
      switch:b:5.4.238) idle; match /dev/mtd27ro "$product" ;;
      switch:a:6.18.44-sc-mt6890.5) "$slots" status |grep -q '"next":"a"' || fail 'selector changed' ;;
      *) fail 'A-only mode requires stock B for installation, or a confirmed pair for switching' ;;
    esac
    if [ "$action" = check ]; then echo "READY $active"; exit 0; fi
    [ "$action" = apply ] && [ "$expected" = "$target" ] || fail 'direction changed'
    mkdir /tmp/e5-install.lock || fail 'busy'
    attached=no mounted=no
    trap cleanup EXIT
    if [ "$mode" = install ]; then
        verify_uploads
        wire_keys
        install_a
    elif [ "$active" = b ]; then
        check_a
    fi
    match /dev/mtd40ro "$stock"
    match /dev/mtd27ro "$product"
    records "$active"
    if [ "$target" = a ]; then /sbin/quec_bootctrl -F; else "$slots" next b; fi
    sync
    records "$target"
    echo "SELECTED $target"
}
main
