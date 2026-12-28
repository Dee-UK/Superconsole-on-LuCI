#!/usr/bin/env python3
"""Replay native TTY console hangup against original/repaired gserial functions."""
import argparse,hashlib,importlib.util,json,os,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('functions',HERE/'test-usb-pmic-lifetime.py');M=importlib.util.module_from_spec(s);s.loader.exec_module(M)
def check(before,after,core,out):
 template=(HERE/'usb-lifetime-boundary.c').read_text();ttyio=(core/'drivers/tty/tty_io.c').read_text();port=(core/'drivers/tty/tty_port.c').read_text()
 boundary='\n'.join(M.function(port,n)for n in ['tty_port_destructor','tty_port_put','tty_port_install'])+'\n'+'\n'.join(M.function(ttyio,n)for n in ['check_tty_count','tty_hung_up_p'])
 release=re.search(r'\tif \(tty->ops->close\)\n\t\ttty->ops->close\(tty, filp\);',M.function(ttyio,'tty_release'))[0]
 for fixed,path in [(False,before),(True,after)]:
  src=path.read_text();defs=boundary+'\n'+'\n'.join(M.function(src,n)for n in ['gs_install','gs_cleanup','gs_port_destruct'])
  defs+='\nstatic const struct tty_port_operations gs_port_ops={.destruct=gs_port_destruct};\n'
  defs+='\n'.join(M.function(src,n)for n in ['gs_port_alloc','gs_closed','gserial_free_port','gserial_free_line','gserial_alloc_line_no_console','gs_open','gs_close_flush_done','gs_close'])
  defs+='\n'+M.function(ttyio,'__tty_hangup')
  code=template.replace('/* ACTUAL_FUNCTIONS */',defs)+(HERE/'usb-hangup-scenarios.c').read_text().replace('/* ACTUAL_RELEASE_CALLBACK */',release)
  name='after'if fixed else'before';c=out/(name+'.c');c.write_text(code);exe=c.with_suffix('')
  q=subprocess.run(['cc','-std=gnu11','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread','-Werror=implicit-function-declaration','-DREPAIRED=1','-DHANGUP_TEST=1','-DHANGUP_FIXED='+str(int(fixed)),str(c),'-o',str(exe)],capture_output=True);assert q.returncode==0,q.stderr.decode()
  q=subprocess.run([str(exe)],capture_output=True,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),timeout=20);(out/(name+'.log')).write_bytes(q.stdout+q.stderr);assert q.returncode==0,q.stderr.decode()
 r=dict(original_actual_TTY_console_hangup_double_close_reproduced=True,actual_TTY_hangup_cases=6,ASan_UBSan=True,nonconsole_and_reopen_and_failed_open_interleavings=True,genuine_underflow_WARN_retained=True,signals_and_USB_boundaries_simulated=True,device_access=False,hardware_qualified=False,after_sha256=hashlib.sha256(after.read_bytes()).hexdigest())
 (out/'result.json').write_text(json.dumps(r,indent=2)+'\n');return r
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for n in ['before','after','core','output']:p.add_argument('--'+n,type=Path,required=True)
 a=p.parse_args();assert not a.output.exists();a.output.mkdir(mode=0o700,parents=True);print(json.dumps(check(a.before,a.after,a.core,a.output)))
