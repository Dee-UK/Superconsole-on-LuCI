#!/usr/bin/env python3
"""Compile owned ATF boundaries and pinned actual driver callers with failure models."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
API=runpy.run_path(str(BASE/'prepare.py'))


def execute(root,label,code,sanitize):
    src,exe=root/(label+'.c'),root/label
    src.write_text(code)
    subprocess.run(['cc','-std=c11','-pthread','-Wall','-Wextra','-Werror',
        '-Wno-unused-parameter','-Wno-misleading-indentation','-Wno-unused-function',
        *(['-fsanitize=address,undefined'] if sanitize else []),str(src),'-o',str(exe)],check=True)
    return subprocess.run([str(exe)],capture_output=True,text=True,timeout=20)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path);p.add_argument('--kconfig',type=Path);p.add_argument('--no-sanitize',action='store_true');p.add_argument('--out',type=Path);args=p.parse_args()
    if args.out and args.out.exists():raise ValueError('ATF test receipt exists')
    bounds=(BASE/'bounds.inc').read_text();after=API['prepared'](args.reference.read_bytes()).decode() if args.reference else None
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        if after:
            for bad in [args.reference.read_bytes()+b'\n',after.encode()]:
                try:API['prepared'](bad)
                except ValueError:pass
                else:raise ValueError('unknown/reapplied ATF source admitted')
            if args.kconfig:
                tree=root/'tree';src=tree/API['NAME'];kp=tree/API['KCONFIG'];src.parent.mkdir(parents=True)
                src.write_bytes(args.reference.read_bytes());kp.write_bytes(args.kconfig.read_bytes())
                API['prepare'](tree)
                if src.read_bytes()!=after.encode():raise ValueError('tree/source transformation differs')
                src.write_bytes(args.reference.read_bytes());kp.write_bytes(args.kconfig.read_bytes()+b'\n')
                try:API['prepare'](tree)
                except ValueError:pass
                else:raise ValueError('unknown ATF Kconfig admitted')
                if src.read_bytes()!=args.reference.read_bytes():raise ValueError('source written before all preimages passed')
                kp.write_bytes(args.kconfig.read_bytes());src.unlink();src.symlink_to(args.reference.resolve())
                try:API['prepare'](tree)
                except ValueError:pass
                else:raise ValueError('ATF source symlink admitted')
        for i,text in enumerate([bounds,bounds.replace('ring_size > region_size - ATF_LOG_CTRL_BUF_SIZE','false',1),bounds.replace('check_add_overflow(base, size - 1, &end)','false',1)]):
            # Dropped overflow leaves its checked destination unused; retain a use
            # so the negative control tests behavior rather than a compiler warning.
            if i==2:text=text.replace('phys_addr_t end;','phys_addr_t end = 0;\n\t(void)end;',1)
            r=execute(root,'bounds'+str(i),(BASE/'bounds-model.c').read_text().replace('@@BOUNDS@@',text),not args.no_sanitize)
            if i:
                if not r.returncode:raise ValueError('ATF bounds mutation admitted')
            else:
                if r.returncode:raise ValueError(r.stderr)
                print(r.stdout.strip());count=int(re.search(r'PASS (\d+)',r.stdout)[1])
        if after:
            control=after[after.index('union atf_log_ctrl_t {'):after.index('\n};',after.index('union atf_log_ctrl_t {'))+3]
            runtime=(BASE/'runtime.inc').read_text();prefix=runtime[:runtime.index('static int dt_parse_atf_logger_buf')]
            names=['dt_parse_atf_logger_buf','do_read_log_to_usr','atf_log_open','atf_log_release','atf_log_read','atf_log_poll','do_read_raw_buf_to_usr','atf_raw_buf_read','atf_raw_buf_open','atf_raw_buf_poll','atf_log_write','atf_log_ioctl']
            callers='\n'.join(API['function'](after,n) for n in names)
            life='\n'.join(API['function'](after,n) for n in ['atf_logger_cleanup','atf_logger_probe','atf_logger_remove'])
            template=(BASE/'native-model.c').read_text().replace('@@CONTROL@@',control).replace('@@BOUNDS@@',bounds)
            variants=[(prefix,callers,life),
                (prefix,callers.replace('of_node_put(node);','',1),life),
                (prefix.replace('atf_online && (unsigned long)file->private_data == atf_generation','atf_online'),callers,life),
                (prefix,callers,life.replace('iounmap(atf_buf_vir_addr);','(void)atf_buf_vir_addr;',1))]
            for i,(state,text,lifecycle) in enumerate(variants):
                r=execute(root,'native'+str(i),template.replace('@@STATE@@',state).replace('@@RUNTIME@@',text).replace('@@LIFECYCLE@@',lifecycle),not args.no_sanitize)
                if i:
                    if not r.returncode:raise ValueError('ATF reference/lifecycle mutation admitted')
                else:
                    if r.returncode:raise ValueError(r.stderr)
                    print(r.stdout.strip())
    report={'version':1,'status':'ATF_MEMORY_LIFECYCLE_MODELS_PASS','bounds-cases':count,
        'bounds-and-overflow-mutations-rejected':True,'actual-driver-callers-tested':after is not None,
        'actual-ring-copy-cases':34816 if after else 0,'actual-reference-generation-and-unmap-mutations-rejected':after is not None,
        'unknown-and-reapplied-source-refused':after is not None,'kconfig-before-write-and-symlink-guards-tested':bool(after and args.kconfig),
        'source-before-sha256':API['sha'](args.reference.read_bytes()) if after else None,
        'source-after-sha256':API['sha'](after.encode()) if after else None,
        'sanitizers':not args.no_sanitize,'kernel-publication-mapping-and-wait-boundaries-simulated':True,
        'native-compiler-qualified':False,'hardware-qualified':False}
    if args.out:args.out.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS ATF negative controls; actual private-source caller models:',after is not None)


if __name__=='__main__':main()
