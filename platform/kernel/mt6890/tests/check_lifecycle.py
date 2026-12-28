#!/usr/bin/env python3
"""Execute shared lifecycle fixtures on actual E5 sources and verified predecessor patches."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
HERE=Path(__file__).resolve().parent/'lifecycle'
def load(name):
 s=importlib.util.spec_from_file_location(name.replace('-','_'),HERE/name);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree',type=Path,required=True);p.add_argument('--donor',type=Path,required=True)
a=p.parse_args()
with tempfile.TemporaryDirectory() as tmp:
 r=Path(tmp);before=r/'before';after=r/'after';before.mkdir();after.mkdir()
 names=['drivers/tty/tty_port.c','drivers/tty/tty_io.c','drivers/nvmem/core.c','drivers/thermal/mediatek/pmic_temp.c','drivers/usb/gadget/function/u_serial.c','drivers/nvmem/mt635x-efuse.c']
 for n in names:
  for out,source in [(after,a.tree),(before,a.donor if n=='drivers/nvmem/mt635x-efuse.c' else a.tree)]:
   q=out/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes((source/n).read_bytes())
 usb='drivers/usb/gadget/function/u_serial.c'
 def reverse(name):
  subprocess.run(['patch','-p1','-R','-F0','--batch'],input=(HERE/name).read_bytes(),cwd=before,check=True,capture_output=True)
 reverse('usb-console-hangup.patch');prior=r/'lifetime-only.c';prior.write_bytes((before/usb).read_bytes())
 reverse('usb-tty-lifetime.patch')
 import hashlib
 if hashlib.sha256((before/usb).read_bytes()).hexdigest()!='761a1e85ee44f3263667abcba43ce9a0a49ca7b5005bbdd5b96cfb946e64022a':
  raise ValueError('USB predecessor source differs')
 m=load('test-usb-pmic-lifetime.py');out=r/'checks';out.mkdir()
 try:
  result=m.usb(before,after,out);result.update(m.pmic(before,after,out))
  hangup=r/'hangup';hangup.mkdir();result['hangup']=load('test-usb-hangup.py').check(prior,after/usb,after,hangup)
 except Exception:
  for log in sorted(r.rglob('*.log')):
   print(log.name + ':\n' + log.read_text(errors='replace'), file=sys.stderr)
  raise
 print(json.dumps(result,indent=2))
