#!/usr/bin/env python3
"""usb-recovery gadget: built only on declared boards whose required DT property exists,
never replaces an existing gadget, binds the declared controller with ACM and ECM."""
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GADGET = ROOT / 'distribution/openwrt/feed/system/usb-recovery/files/usr/libexec/usb-recovery/gadget'
failures = []


def check(ok, name, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append((name, detail))


def run(conf_text, udc=True, require=True, existing=False):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        sysfs, cfs = d / 'sys', d / 'cfg'
        (cfs / 'usb_gadget').mkdir(parents=True)
        if existing:
            (cfs / 'usb_gadget/other').mkdir()
        if udc:
            (sysfs / 'class/udc/11201000.usb').mkdir(parents=True)
        req = d / 'dt-prop'
        if require:
            req.write_text('')
        conf = d / 'board.conf'
        conf.write_text(conf_text.replace('@REQ@', str(req)))
        env = dict(os.environ, USB_RECOVERY_CONF=str(conf), USB_RECOVERY_CONFIGFS=str(cfs), USB_RECOVERY_SYSFS=str(sysfs))
        r = subprocess.run(['sh', str(GADGET), 'up'], capture_output=True, text=True, env=env, timeout=60)
        g = cfs / 'usb_gadget/recovery'
        return {'exists': g.exists(),
                'udc': (g / 'UDC').read_text().strip() if (g / 'UDC').exists() else None,
                'links': sorted(p.name for p in (g / 'configs/c.1').iterdir() if p.is_symlink()) if g.exists() else [],
                'other': (cfs / 'usb_gadget/other').exists(), 'err': r.stderr}


def role_checks():
    helper = ROOT / 'distribution/openwrt/feed/system/usb-role-device/files/usr/libexec/superconsole/usb-role-device'
    with tempfile.TemporaryDirectory() as tmp:
        sysfs = Path(tmp).resolve()
        ctrl = sysfs / 'devices/platform/11201000.usb'
        (ctrl / 'of_node').mkdir(parents=True)
        compat = ctrl / 'of_node/compatible'
        compat.write_bytes(b'mediatek,mt6890-mtu3\0mediatek,mtu3\0')
        roles = sysfs / 'class/usb_role'
        roles.mkdir(parents=True)
        provider = ctrl / 'usb_role/switch'
        provider.mkdir(parents=True)
        (roles / 'switch').symlink_to(provider)
        role = provider / 'role'
        role.write_text('host\n')
        udc = sysfs / 'class/udc' / ctrl.name
        udc.parent.mkdir()
        target = ctrl / 'udc' / ctrl.name
        target.mkdir(parents=True)
        udc.symlink_to(target)
        (sysfs / 'kernel').mkdir()
        (sysfs / 'kernel/notes').write_bytes(b'fixture')
        expected = sysfs / 'expected'
        expected.write_text(hashlib.sha256(b'fixture').hexdigest() + '\n')
        env = dict(os.environ, USB_RECOVERY_SYSFS=str(sysfs), KERNEL_IDENTITY_EXPECTED=str(expected))

        def select(name=ctrl.name):
            return subprocess.run(['sh', str(helper), name], env=env,
                                  capture_output=True, timeout=10).returncode == 0

        check(not select('') and not select('../bad'), 'explicit controller required')
        (sysfs / 'kernel/notes').write_bytes(b'different')
        check(not select() and role.read_text() == 'host\n', 'wrong build rejected before role write')
        (sysfs / 'kernel/notes').write_bytes(b'fixture')
        (roles / 'second').symlink_to(provider)
        check(not select() and role.read_text() == 'host\n', 'ambiguous providers rejected')
        (roles / 'second').unlink()
        check(select() and role.read_text() == 'device\n', 'matching build selects device role')
        check(select(), 'already in device role')
        udc.unlink()
        udc.symlink_to(sysfs / 'kernel')
        check(not select(), 'foreign UDC refused')
        udc.unlink()
        udc.symlink_to(target)
        role.unlink()
        mode = ctrl / 'role_mode'
        mode.write_text('device\n')
        check(select(), 'read-only role_mode and matching UDC')
        mode.write_text('host\n')
        check(not select() and mode.read_text() == 'host\n', 'read-only host never switched')
        compat.write_bytes(b'other,controller\0')
        mode.write_text('device\n')
        check(not select(), 'incompatible controller rejected')


role_checks()
CONF = 'UR_UDC=11201000.usb\nUR_REQUIRE=@REQ@\n'
r = run(CONF)
check(r['exists'] and r['udc'] == '11201000.usb', 'declared board: gadget bound to the declared controller', r)
check(r['links'] == ['acm.gs0', 'ecm.usb0'], 'gadget carries the serial console and ECM link', r)
r = run(CONF, require=False)
check(not r['exists'], 'required DT property absent: no gadget', r)
r = run(CONF, existing=True)
check(not r['exists'] and r['other'], 'existing gadget is never replaced', r)
r = run('UR_UDC=11201000.usb\nUR_REQUIRE=\n', udc=False)
check(not r['exists'], 'controller absent: no gadget (bounded wait)', r)
print('%d failure(s)' % len(failures))
sys.exit(1 if failures else 0)
