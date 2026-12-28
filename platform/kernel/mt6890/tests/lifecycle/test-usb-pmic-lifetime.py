#!/usr/bin/env python3
"""Run real before/after kernel functions at simulated host hardware boundaries."""
import argparse
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

HERE=Path(__file__).resolve().parent
def function(text,name):
    pattern=r'(?m)^(?:static\s+)?(?:struct\s+\w+\s*\*|int|void)\s*'+name+r'\([^;]*?\)\n\{'
    match=re.search(pattern,text);assert match,name
    end=text.index('\n}',match.end())+2
    return text[match.start():end]

def usb(before,after,out):
    template=(HERE/'usb-lifetime-boundary.c').read_text()
    ttyport=(before/'drivers/tty/tty_port.c').read_text()
    ttyio=(before/'drivers/tty/tty_io.c').read_text()
    boundary='\n'.join(function(ttyport,n)for n in ['tty_port_destructor','tty_port_put','tty_port_install'])+'\n'+function(ttyio,'check_tty_count')+'\n'+function(ttyio,'tty_hung_up_p')
    for fixed,root in [(False,before),(True,after)]:
        source=(root/'drivers/usb/gadget/function/u_serial.c').read_text()
        names=(['gs_install','gs_cleanup','gs_port_destruct']if fixed else [])
        # The destructor table is a native registration, not test-owned behavior.
        definitions=boundary+'\n'+'\n'.join(function(source,n)for n in names)+'\n'
        if fixed:definitions+='static const struct tty_port_operations gs_port_ops = {.destruct=gs_port_destruct};\n'
        definitions+='\n'.join(function(source,n)for n in ['gs_port_alloc','gs_closed','gserial_free_port','gserial_free_line','gserial_alloc_line_no_console','gs_open','gs_close_flush_done','gs_close'])
        code=template.replace('/* ACTUAL_FUNCTIONS */',definitions)
        c=out/('usb-after.c'if fixed else'usb-before.c');c.write_text(code);exe=c.with_suffix('')
        args=['cc','-std=gnu11','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread','-Werror=implicit-function-declaration','-DREPAIRED='+str(int(fixed)),str(c),'-o',str(exe)]
        q=subprocess.run(args,capture_output=True);assert q.returncode==0,q.stderr.decode()
        env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:abort_on_error=0')
        q=subprocess.run([str(exe)],env=env,capture_output=True,timeout=20)
        c.with_suffix('.log').write_bytes(q.stdout+q.stderr)
        if fixed:assert q.returncode==0,q.stderr.decode()
        else:assert q.returncode!=0 and b'heap-use-after-free'in q.stderr,'Original lifetime fault not reproduced'
    return dict(original_actual_TTY_port_use_after_free_reproduced=True,actual_gserial_TTY_scenarios=7,
                ASan_and_UBSan=True,retirement_thread_and_close_interleaving=True,
                genuine_underflow_WARN_retained=True,host_boundaries_simulated=True,device_access=False)

def pmic(before,after,out):
    template=(HERE/'pmic-registration-boundary.c').read_text()
    core=(before/'drivers/nvmem/core.c').read_text()
    consumer=(before/'drivers/thermal/mediatek/pmic_temp.c').read_text()
    structs='\n'.join(re.search(r'struct '+n+r' \{.*?^};',consumer,re.M|re.S)[0]for n in ['pmic_cali_data','pmic_efuse_data'])
    block=re.search(r'\tif \(config->add_legacy_fixed_of_cells\) \{.*?\n\t}',core,re.S)[0]
    common='\n'.join(function(core,n)for n in ['nvmem_add_cells_from_legacy_of','of_nvmem_cell_get','nvmem_cell_get'])+'\n'+structs+'\n'+function(consumer,'mt6330_read_efuse')
    for fixed,root in [(False,before),(True,after)]:
        source=(root/'drivers/nvmem/mt635x-efuse.c').read_text()
        definitions=common+'\n'+function(source,'mt635x_efuse_probe')
        code=template.replace('/* ACTUAL_FUNCTIONS */',definitions).replace('/* ACTUAL_REGISTRATION_BLOCK */',block)
        c=out/('pmic-after.c'if fixed else'pmic-before.c');c.write_text(code);exe=c.with_suffix('')
        q=subprocess.run(['cc','-std=gnu11','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-Werror=implicit-function-declaration','-DREPAIRED='+str(int(fixed)),str(c),'-o',str(exe)],capture_output=True)
        assert q.returncode==0,q.stderr.decode()
        q=subprocess.run([str(exe)],env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),capture_output=True,timeout=20)
        c.with_suffix('.log').write_bytes(q.stdout+q.stderr)
        assert q.returncode==0,q.stderr.decode()
    return dict(original_PMIC_registration_failure_reproduced=True,actual_PMIC_registration_cases=7,
                captured_DT_name_and_offset_preserved=True,six_calibration_words_and_four_channels_verified=True,
                failed_deferred_short_reads_preserved=True,single_acquire_release=True,
                provider_core_consumer_actual_C=True,hardware_regmap_DT_allocations_simulated=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['before','after','output']:p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();assert not a.output.exists();a.output.mkdir(mode=0o700,parents=True)
    pins=json.loads((HERE/'usb-pmic-inputs.json').read_text())
    for name,digest in dict(pins['source'],**pins['kernel_boundary_source']).items():
        assert hashlib.sha256((a.before/name).read_bytes()).hexdigest()==digest,name
    spec=importlib.util.spec_from_file_location('usb_pmic_repair',HERE/'usb-pmic-repair.py')
    repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)
    before={n:(a.before/n).read_bytes()for n in pins['source']}
    patch=(HERE/'usb-tty-lifetime.patch').read_bytes()
    assert repair.changes(before,pins,patch)=={n:(a.after/n).read_bytes()for n in before}
    bad=dict(before);name=next(iter(bad));bad[name]+=b'\n'
    try:repair.changes(bad,pins,patch)
    except AssertionError:pass
    else:raise AssertionError('changed source accepted')
    r=usb(a.before,a.after,a.output)
    r.update(pmic(a.before,a.after,a.output))
    if 'hangup_patch' in pins:
        spec=importlib.util.spec_from_file_location('hangup',HERE/'test-usb-hangup.py')
        hangup=importlib.util.module_from_spec(spec);spec.loader.exec_module(hangup)
        prior=a.output/'lifetime-only.c'
        oldpins=dict(pins);oldpins.pop('hangup_patch')
        prior.write_bytes(repair.changes(before,oldpins,patch)['drivers/usb/gadget/function/u_serial.c'])
        out=a.output/'hangup';out.mkdir()
        r['console_hangup']=hangup.check(prior,a.after/'drivers/usb/gadget/function/u_serial.c',a.before,out)
    r.update(changed_input_refused=True,exact_source_repair_reproduced=True,
             test_source_sha256={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest()for n in ["test-usb-pmic-lifetime.py","usb-lifetime-boundary.c","pmic-registration-boundary.c","test-usb-hangup.py","usb-hangup-scenarios.c","usb-console-hangup.patch"]},
             hardware_qualified=False,source_sha256={str(p.relative_to(a.after)):hashlib.sha256(p.read_bytes()).hexdigest()for p in a.after.rglob('*')if p.is_file()})
    (a.output/'result.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))

if __name__=='__main__':main()
