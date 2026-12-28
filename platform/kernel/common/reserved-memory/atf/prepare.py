#!/usr/bin/env python3
"""Opt-in exact-source ATF logger bounds, publication and teardown hardening."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

BASE = Path(__file__).resolve().parent
SOURCE = runpy.run_path(str(BASE.parents[1] / 'source/compose.py'))
NAME = 'drivers/misc/mediatek/atf/atf_logger.c'
KCONFIG = 'drivers/misc/mediatek/atf/Kconfig'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def function(text, name):
    heads = list(re.finditer(r'(?m)^static (?:int|void|long|ssize_t|unsigned int) (?:__init |__exit )?' + re.escape(name) + r'\(', text))
    if len(heads) != 1:raise ValueError('ATF function context differs: ' + name)
    start = heads[0].start();end = text.find('\n}\n', start)
    if end < 0:raise ValueError('ATF function ending differs: ' + name)
    return text[start:end+3]


def once(text, old, new):
    if text.count(old) != 1:raise ValueError('ATF source context is not unique')
    return text.replace(old, new, 1)


def transform(raw):
    text = raw.decode()
    text = once(text, '#include <linux/of.h>', '#include <linux/of.h>\n#include <linux/overflow.h>')
    text = once(text, 'static struct mutex atf_raw_buf_mutex;\n', '')
    text = once(text, 'static wait_queue_head_t    atf_log_wq;', 'static DECLARE_WAIT_QUEUE_HEAD(atf_log_wq);')
    text = once(text, '\tmutex_init(&atf_raw_buf_mutex);\n', '')
    runtime = (BASE/'runtime.inc').read_text()
    names = ['dt_parse_atf_logger_buf', 'do_read_log_to_usr', 'atf_log_open', 'atf_log_release',
             'atf_log_read', 'atf_log_poll', 'do_read_raw_buf_to_usr', 'atf_raw_buf_read',
             'atf_raw_buf_open', 'atf_raw_buf_poll']
    # Keep each native operation in its original location relative to the fops.
    for name in names:text = once(text, function(text, name), function(runtime, name))
    helpers = runtime[:runtime.index('static int dt_parse_atf_logger_buf')]
    text = once(text, '#if defined(CONFIG_OF)\nstatic int dt_parse_atf_logger_buf',
        (BASE/'bounds.inc').read_text()+'\n'+helpers+'\n#if defined(CONFIG_OF)\nstatic int dt_parse_atf_logger_buf')
    for name in ['atf_log_write', 'atf_log_ioctl']:
        old = function(text, name)
        # Keep the existing SMC and ioctl behavior, but exclude detached handles.
        body = old[old.index('{')+1:old.rindex('}')]
        if name == 'atf_log_write':
            body = once(body, '\tif (count < 12)', '\tmutex_lock(&atf_mutex);\n\tif (!atf_live(file)) {\n\t\tmutex_unlock(&atf_mutex);\n\t\treturn -ENODEV;\n\t}\n\n\tif (count < 12)')
            body = once(body, '\treturn count;', '\tmutex_unlock(&atf_mutex);\n\treturn count;')
        else:
            body = '\n\tlong ret;\n\n\tmutex_lock(&atf_mutex);\n\tret = atf_live(flip) ? 0 : -ENODEV;\n\tmutex_unlock(&atf_mutex);\n\treturn ret;\n'
        text = once(text, old, old[:old.index('{')+1]+body+'}\n')
    text = once(text, function(text, 'atf_logger_probe'), (BASE/'lifecycle.inc').read_text())
    text = once(text, function(text, 'atf_log_exit'), '')
    # lifecycle.inc already supplied the new remove operation; remove the old one.
    old = 'static void atf_logger_remove(struct platform_device *dev)\n{\n}\n'
    text = once(text, old, '')
    text = once(text, 'static int __init atf_log_init(void)',
        'static void __exit atf_log_exit(void)\n{\n\tplatform_driver_unregister(&atf_logger_driver_probe);\n}\n\nstatic int __init atf_log_init(void)')
    return text.encode()


def prepared(raw):
    lock = json.loads((BASE/'source.lock.json').read_text())
    for name, digest in lock['owned-helpers'].items():
        if sha((BASE/name).read_bytes()) != digest:raise ValueError('ATF owned helper differs: '+name)
    if sha(raw) != lock['before']:raise ValueError('ATF preimage differs')
    after = transform(raw)
    if sha(after) != lock['after']:raise ValueError('ATF postimage differs')
    return after


def prepared_kconfig(raw):
    lock=json.loads((BASE/'source.lock.json').read_text())['kconfig']
    if sha(raw)!=lock['before']:raise ValueError('ATF Kconfig preimage differs')
    after=once(raw.decode(),'depends on HAVE_ARM_SMCCC && ARCH_MEDIATEK && OF\n',
        'depends on HAVE_ARM_SMCCC && ARCH_MEDIATEK && OF && OF_RESERVED_MEM\n').encode()
    if sha(after)!=lock['after']:raise ValueError('ATF Kconfig postimage differs')
    return after


def prepare(tree):
    if any(p.is_symlink() for p in (tree,*tree.parents)):raise ValueError('ATF source symlink')
    path=SOURCE['safe_file'](tree,NAME);before=path.read_bytes();after=prepared(before)
    kp=SOURCE['safe_file'](tree,KCONFIG);kb=kp.read_bytes();ka=prepared_kconfig(kb)
    path.write_bytes(after)
    kp.write_bytes(ka)
    return {'version':1,'stage':'atf-checked-memory-lifecycle-v1','source':NAME,
        'before-sha256':sha(before),'after-sha256':sha(after),
        'kconfig':{'source':KCONFIG,'before-sha256':sha(kb),'after-sha256':sha(ka)},
        'scope':'Opt-in subsequent MT6890 source; no frozen cohort modification',
        'native-compiler-qualified':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    if a.receipt.exists():raise ValueError('ATF receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree),indent=2)+'\n')
