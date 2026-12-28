#!/usr/bin/env python3
"""Run actual owned WED parser against mock or pinned native type declarations."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
BASE=Path(__file__).resolve().parent
API=runpy.run_path(str(BASE/'prepare.py'))
MOCK='''struct mtk_wed_wo_memory_region { void *addr; phys_addr_t phy_addr; u32 size; bool shared,consumed; };
struct mtk_wed_fw_region { u8 prefix[8]; __le32 len,addr; u8 tail[5]; } __packed;
struct mtk_wed_fw_trailer { u8 prefix[7],num_region; u8 tail[9]; };'''


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path);p.add_argument('--soc',choices=['mt6890','mt6990']);p.add_argument('--no-sanitize',action='store_true');p.add_argument('--out',type=Path);a=p.parse_args()
 if bool(a.reference)!=bool(a.soc):raise ValueError('native reference and SoC must be supplied together')
 if a.out and a.out.exists():raise ValueError('WED receipt exists')
 types=MOCK;after=None
 if a.reference:
  lock=json.loads((BASE/'source.lock.json').read_text())['sources'][a.soc];h=(a.reference/'mtk_wed_wo.h').read_bytes()
  if API['sha'](h)!=lock['native-header-sha256']:raise ValueError('WED native declarations differ')
  types='\n'.join(re.search(r'struct '+n+r' \{.*?\n\}(?: __packed)?;',h.decode(),re.S)[0] for n in ['mtk_wed_wo_memory_region','mtk_wed_fw_region','mtk_wed_fw_trailer'])
  raw=(a.reference/'mtk_wed_mcu.c').read_bytes()
  after=API['prepared'](raw,a.soc).decode()
  for invalid in [raw+b'\n',after.encode()]:
   try:API['prepared'](invalid,a.soc)
   except ValueError:pass
   else:raise ValueError('unknown/repeated WED source stage admitted')
  start=after.index('static int\nmtk_wed_mcu_load_firmware(');loader=after[start:after.index('\n}\n',start)+3]
  if not loader.index('sc_wed_fw_layout(fw, &payload, &count)')<loader.index('trailer = (void *)'):raise ValueError('loader logs trailer before bounds admission')
 helper=(BASE/'firmware.inc').read_text();template=(BASE/'parser-model.c').read_text().replace('@@TYPES@@',types)
 count=0
 with tempfile.TemporaryDirectory() as tmp:
  for index,text in enumerate([helper,helper.replace('length > payload - offset','false',1),helper.replace('for (pass = 0; pass < 2; pass++)','for (pass = 1; pass < 2; pass++)',1),helper.replace('fw->size < sizeof(*trailer)','false',1)]):
   src=Path(tmp)/('model'+str(index)+'.c');exe=src.with_suffix('');src.write_text(template.replace('@@PARSER@@',text))
   subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter',*(['-fsanitize=address,undefined'] if not a.no_sanitize else []),str(src),'-o',str(exe)],check=True)
   result=subprocess.run([str(exe)],capture_output=True,text=True)
   if index:
    if result.returncode==0:raise ValueError('unsafe WED parser mutation admitted')
   else:
    if result.returncode:raise ValueError(result.stderr)
    print(result.stdout.strip());count=int(re.search(r'PASS (\d+)',result.stdout)[1])
 report={'version':1,'scope':'Owned native WED parser bounds only; not complete WED mapping/ownership/lifetime qualification','soc':a.soc,'actual-parser-cases':count,'actual-pinned-native-declarations':bool(after),'pre-log-loader-guard-source-checked':bool(after),'malformed-length-early-copy-short-trailer-mutations-rejected':True,'sanitizers':not a.no_sanitize,'native-compiler-qualified':False,'hardware-qualified':False}
 if a.out:a.out.write_text(json.dumps(report,indent=2)+'\n')
 print('PASS WED firmware parser mutations; pinned native declarations:',bool(after))


if __name__=='__main__':main()
