#!/usr/bin/env python3
"""Compose pinned OpenWrt button uevents into the matching native kernel cohort."""
import argparse
import hashlib
import json
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]

def wire(tree,source,receipt):
    lock=json.loads((BASE/'buttons-source.lock.json').read_text())
    paths=[tree/n for n in lock['parents']]+[tree/lock['destination'],source]
    if receipt.exists() or any(q.is_symlink() for p in paths for q in [p,*p.parents]):raise ValueError('existing receipt or symlink')
    if paths[-2].exists():raise ValueError('button source already present')
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=lock['source']['sha256']:raise ValueError('button source identity differs')
    pending={}
    for name,sha in lock['parents'].items():
        p=tree/name;before=p.read_bytes()
        if hashlib.sha256(before).hexdigest()!=sha:raise ValueError('button Kbuild parent differs')
        if name.endswith('Kconfig'):
            if not before.endswith(b'endif\n'):raise ValueError('keyboard menu boundary differs')
            addition=b'''config KEYBOARD_GPIO_HOTPLUG
	tristate "GPIO buttons with native OpenWrt uevents"
	depends on GPIOLIB && OF && NET
	depends on KEYBOARD_GPIO = n && KEYBOARD_GPIO_POLLED = n
	help
	  Supply standard OpenWrt button uevents from gpio-keys and
	  gpio-keys-polled nodes. Only this provider may own those nodes.

'''
            after=before[:-6]+addition+b'endif\n'
        else:after=before+b'obj-$(CONFIG_KEYBOARD_GPIO_HOTPLUG) += gpio-button-hotplug.o\n'
        pending[name]=(before,after)
    # All inputs and parent anchors validated before mutation.
    pending[lock['destination']]=(b'',raw)
    for name,(_,after) in pending.items():(tree/name).write_bytes(after)
    receipt.write_text(json.dumps({'source':lock['source'],'changes':{n:{'before':hashlib.sha256(b).hexdigest() if b else None,'after':hashlib.sha256(a).hexdigest()} for n,(b,a) in pending.items()},'scope':'single uevent provider; native input alternatives must remain disabled'},indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('tree','source','receipt'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();wire(a.tree,a.source,a.receipt)
