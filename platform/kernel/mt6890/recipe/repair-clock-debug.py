#!/usr/bin/env python3
"""Contained diagnostic correctness fixes, independent of hardware clock policy."""
import argparse
import hashlib
import json
from pathlib import Path

NAME = 'drivers/clk/mediatek/clkdbg.c'
BEFORE = 'd8c2a0f4eeeb976023aa4ccdc2075cc8fe8bae4d63358eb05c34594c649db9c9'
AFTER = 'c07cfd009597d4e3d2aa5c6393a27c6bb3fd495a87518739005ed87352457a4b'


def transform(raw):
    if hashlib.sha256(raw).hexdigest() != BEFORE:
        raise ValueError('unexpected clock diagnostic source')
    s = raw.decode()
    old = 'struct provider_clk *pvdck = get_all_provider_clks();\n\n\tfor (; pvdck->ck != NULL; pvdck++) {\n\t\tif (!strcmp(pvdck->ck_name, name))'
    new = 'struct provider_clk *pvdck;\n\n\tif (!name)\n\t\treturn NULL;\n\tpvdck = get_all_provider_clks();\n\n\tfor (; pvdck->ck != NULL; pvdck++) {\n\t\tif (!strcmp(pvdck->ck_name, name))'
    if s.count(old) != 1:
        raise ValueError('clock lookup anchor changed')
    s = s.replace(old, new, 1)
    for name, count in [('clk',3),('parent',1)]:
        old = 'return PTR_ERR('+name+');'
        if s.count(old) != count:
            raise ValueError('clock error paths changed')
        s = s.replace(old,'return IS_ERR('+name+') ? PTR_ERR('+name+') : -ENOENT;')
    old = '\tspm_pwr_status = read_spm_pwr_status();'
    if s.count(old) != 1:
        raise ValueError('power snapshot anchor changed')
    s = s.replace(old,'\tu32 *live = read_spm_pwr_status();\n\n\tif (live)\n\t\tmemcpy(spm_pwr_status, live, sizeof(u32) * STA_NUM);',1)
    return s.encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True)
    p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args(); target=a.tree/NAME
    if a.receipt.exists() or any(p.is_symlink() for p in [target,*target.parents]):
        raise ValueError('existing receipt or symlink source')
    result=transform(target.read_bytes())
    if hashlib.sha256(result).hexdigest()!=AFTER:
        raise ValueError('clock diagnostic output differs')
    target.write_bytes(result)
    a.receipt.write_text(json.dumps({'path':NAME,'before':BEFORE,'after':AFTER,
        'hardware_policy_changed':False,'hardware_qualified':False},indent=2)+'\n')


if __name__=='__main__': main()
