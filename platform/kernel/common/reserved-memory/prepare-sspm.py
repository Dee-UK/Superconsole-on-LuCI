#!/usr/bin/env python3
"""Hash-guarded SSPM shared-memory correction; no vendor source is stored here."""
import argparse
import hashlib
import json
from pathlib import Path
BASE = Path(__file__).resolve().parent
PREFIX = 'drivers/misc/mediatek/sspm/v2/'
sha = lambda data: hashlib.sha256(data).hexdigest()


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('SSPM source context differs')
    return text.replace(old, new, 1)


def transform(name, raw):
    text = raw.decode()
    if name == 'sspm_reservedmem.c':
        text = once(text, '#include <linux/of.h>', '#include <linux/overflow.h>\n#include <linux/of.h>')
        start = text.index('static void sspm_reserve_memory_ioremap(')
        end = text.index('phys_addr_t sspm_reserve_mem_get_phys(', start)
        text = text[:start] + (BASE/'sspm-memory.inc').read_text() + '\n' + text[end:]
        start = text.index('int sspm_reserve_memory_init(void)')
        end = text.index('void sspm_lock_emi_mpu(void)', start)
        text = text[:start] + (BASE/'sspm-init.inc').read_text() + '\n' + text[end:]
    elif name == 'sspm_helper.c':
        text = once(text, '#include <linux/atomic.h>', '#include <linux/atomic.h>\n#include <linux/errno.h>')
        text = once(text, 'if (atomic_inc_return(&sspm_inited) != 1)\n\t\treturn 0;',
                    'int ret;\n\n\tret = atomic_cmpxchg(&sspm_inited, 0, -1);\n'
                    '\tif (ret)\n\t\treturn ret == 1 ? 0 : -EBUSY;')
        text = once(text, '\t\tgoto error;\n\t}\n\n#ifdef CONFIG_OF_RESERVED_MEM',
                    '\t\tret = -ENOMEM;\n\t\tgoto error;\n\t}\n\n#ifdef CONFIG_OF_RESERVED_MEM')
        for call in ('sspm_reserve_memory_init', 'sspm_sysfs_init', 'sspm_plt_init', 'sspm_timesync_init'):
            text = once(text, 'if ('+call+'()) {', 'if ((ret = '+call+'())) {')
        # No readiness on failure. Keep failed init latched: other services may have
        # registered callbacks; a partial re-entry would be unsafe without full teardown.
        text = once(text, 'error:\n\tatomic_set(&sspm_inited, 1);\n\treturn -1;',
                    'error:\n\tsspm_ready = 0;\n\treturn ret < 0 ? ret : -EIO;')
        # Preflight memory before mailbox/IPI registration or any dependent service.
        marker = '\tpr_debug("[SSPM] mbox probe\\n");'
        text = once(text, marker, '#ifdef CONFIG_OF_RESERVED_MEM\n'
                    '\tret = sspm_reserve_memory_init();\n\tif (ret)\n\t\treturn ret;\n#endif\n\n'+marker)
        text = once(text, '\tpr_info("[SSPM] sspm_pdrv probe Done.\\n");\n\n\tsspm_module_init();',
                    '\tret = sspm_module_init();\n\tif (ret)\n\t\treturn ret;\n\n'
                    '\tpr_info("[SSPM] sspm_pdrv probe Done.\\n");')
    else:
        raise ValueError('unknown SSPM source')
    return text.encode()


def receipt_for(lock):
    return {'version': 1, 'fix': 'sspm-checked-shared-memory-v1', 'files': lock['files'],
            'mandatory-power-management-retained': True, 'hardware-qualified': False}


def verify_prepared(tree, receipt, lock=None):
    """Reuse a prior stage only with its exact receipt and actual postimages."""
    if lock is None:
        lock = json.loads((BASE/'source.lock.json').read_text())
    if receipt.is_symlink() or json.loads(receipt.read_text()) != receipt_for(lock):
        raise ValueError('SSPM existing receipt differs')
    for name, row in lock['files'].items():
        path = tree/PREFIX/name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('SSPM source symlink')
        if sha(path.read_bytes()) != row['after']:
            raise ValueError('SSPM prepared source differs: '+name)


def prepare(tree):
    lock = json.loads((BASE/'source.lock.json').read_text())
    outputs = {}
    for name, row in lock['files'].items():
        path = tree/PREFIX/name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('SSPM source symlink')
        raw = path.read_bytes()
        if sha(raw) != row['before']:
            raise ValueError('SSPM preimage differs: '+name)
        data = transform(name, raw)
        if sha(data) != row['after']:
            raise ValueError('SSPM output differs: '+name)
        outputs[path] = data
    for path, data in outputs.items():
        path.write_bytes(data)
    return receipt_for(lock)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    p.add_argument('--verify-existing', action='store_true',
                   help='verify exact prior receipt/postimages without changing either')
    a = p.parse_args()
    if a.verify_existing:
        verify_prepared(a.tree, a.receipt)
    else:
        if a.receipt.exists():
            raise ValueError('SSPM receipt already exists')
        a.receipt.write_text(json.dumps(prepare(a.tree), indent=2)+'\n')
