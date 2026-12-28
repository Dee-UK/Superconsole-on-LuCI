#!/usr/bin/env python3
"""Apply reviewed common reconciliation and quality steps to the exact composed BSP."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
BASE=Path(__file__).resolve().parent.parent

p=argparse.ArgumentParser(description=__doc__)
for n in ('tree','donor','receipts'):p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args();a.receipts.mkdir(parents=True,exist_ok=True)
receipt=a.receipts/'memory-reference-delta.json'
if receipt.exists():raise ValueError('memory receipt already exists')
spec=importlib.util.spec_from_file_location('memory',BASE/'recipe/complete-memory.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
lock_path=BASE/'memory-closure.lock.json';lock=json.loads(lock_path.read_text())
for name,expected in lock['imports'].items():
 if m.digest((a.tree/name).read_bytes())!=expected:raise ValueError('reference memory input differs: '+name)
lock['parents']={}
rows=json.loads((BASE/'source.lock.json').read_text())['memory']['files']
changes=m.complete(a.tree,a.donor,lock,rows)
receipt.write_text(json.dumps({'stage':'composed-BSP-memory','lock_sha256':m.digest(lock_path.read_bytes()),'changes':changes},indent=2)+'\n')
for name in ('reconcile-modem','reconcile-medmcu-memory','repair-optional-ppe','reconcile-power','reconcile-product-init','repair-clock-debug','repair-timer-irq','repair-yaffs-wrapper','repair-yaffs-remount','repair-modem-format','repair-ccci-copy-fault','repair-thermal-errors','reconcile-pwm'):
 subprocess.run([sys.executable,'-I',str(BASE/'recipe'/f'{name}.py'),'--tree',str(a.tree),'--receipt',str(a.receipts/f'{name}.json')],check=True)
print('Reviewed memory, modem, power and quality stages applied; no hardware operation')
subprocess.run([sys.executable, '-I', str(BASE.parent/'common/wireless/prepare-eeprom.py'),
                '--soc', 'mt6890', '--tree', str(a.tree),
                '--receipt', str(a.receipts/'wireless-calibration-source.json')], check=True)

subprocess.run([sys.executable, '-I', str(BASE.parent/'common/reserved-memory/prepare-sspm.py'),
                '--tree', str(a.tree), '--receipt', str(a.receipts/'sspm-source.json')], check=True)
