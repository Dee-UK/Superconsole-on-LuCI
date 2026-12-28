#!/usr/bin/env python3
"""Exercise the native helper with isolated mock MIPC; never contact a modem."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

STUB = r'''
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <pthread.h>
#include <unistd.h>
typedef struct {unsigned action;unsigned fields;} msg;
static void (*original)(msg*,void*);
static void *original_context;
static msg result={1,0},ack={0,0};
static void emit(void){original(&result,original_context);}
static void *later(void *p){(void)p;usleep(100000);emit();return 0;}
int mipc_init(const char *name){return strcmp(name,"mipc_wan_cli") ? -1 : 0;}
msg *mipc_msg_init(uint32_t id,uint32_t sim){if(id!=0x44b||sim!=0x10)return 0;return calloc(1,sizeof(msg));}
int mipc_msg_add_tlv(msg *m,uint16_t tag,uint16_t n,const void *v){
 if(tag==0x100&&n==1){m->action=*(uint8_t*)v;m->fields|=1;}
 else if(tag==0x103&&n==1&&*(uint8_t*)v==0)m->fields|=2;
 else if(tag==0x104&&n==2&&(*(uint16_t*)v==4||*(uint16_t*)v==0x80))m->fields|=4;
 else return -1;
 return 0;
}
int mipc_msg_async_api(msg *m,void (*cb)(msg*,void*),void *unused,void *context){
 (void)unused;const char *mode=getenv("MOCK_MODE");
 if(m->action){
  if(m->fields!=7)return -1;
  original=cb;original_context=context;
  if(!strcmp(mode,"submit_reject"))return -1;
  if(!strcmp(mode,"natural"))emit();
  return 0;
 }
 if(m->fields!=1 || !strcmp(mode,"abort_reject"))return -1;
 if(!strcmp(mode,"original_only")){emit();return 0;}
 if(!strcmp(mode,"result_first")){emit();cb(&ack,context);return 0;}
 cb(&ack,context);
 if(strcmp(mode,"ack_only")){pthread_t t;pthread_create(&t,0,later,0);pthread_detach(t);}
 return 0;
}
uint8_t *mipc_msg_serialize(msg *m,uint16_t *len){
 if(m->action){
  FILE *f=fopen(getenv("MOCK_CAPTURE"),"rb");if(!f)return 0;
  fseek(f,0,SEEK_END);long size=ftell(f);rewind(f);
  uint8_t *b=malloc(size);fread(b,1,size,f);fclose(f);*len=size;return b;
 }
 uint8_t *b=calloc(1,24);uint8_t header[]={0x84,0x19,0x54,0x24};memcpy(b,header,4);
 b[10]=0x4c;b[11]=4;b[14]=8;b[18]=4;*len=24;return b;
}
'''

class NativeScan(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
  source=Path(__file__).with_name('network-scan-native.c')
  (cls.root/'scan.c').write_text(source.read_text().replace('/tmp/modemctl-network-scan.lock',str(cls.root/'scan.lock')))
  (cls.root/'sdk.c').write_text(STUB)
  cc=os.environ.get('CC','cc');shared='-dynamiclib' if sys.platform=='darwin' else '-shared'
  subprocess.run([cc,shared,'-fPIC','-pthread',str(cls.root/'sdk.c'),'-o',str(cls.root/'libmipc_msg.so')],check=True)
  cls.exe=cls.root/'scan'
  subprocess.run([cc,'-std=c11','-D_DEFAULT_SOURCE',str(cls.root/'scan.c'),'-ldl','-o',str(cls.exe)],check=True)
  cls.capture=source.parent.parent/'testdata/scan/native/native-both-configured-20261015T091427Z.bin'
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def env(self,mode):
  env=dict(os.environ,MOCK_MODE=mode,MOCK_CAPTURE=str(self.capture))
  env['DYLD_LIBRARY_PATH' if sys.platform=='darwin' else 'LD_LIBRARY_PATH']=str(self.root)
  return env
 def run_mode(self,mode):
  return subprocess.run([str(self.exe),'2','60'],input='stop\n',text=True,capture_output=True,env=self.env(mode),timeout=12)
 def test_original_and_ack_remain_distinct(self):
  for mode in ('natural','ack_first','result_first'):
   with self.subTest(mode=mode):
    run=self.run_mode(mode);self.assertEqual(run.returncode,0,run.stderr)
    rows=[line[5:] for line in run.stdout.splitlines() if line.startswith('SCAN ')]
    self.assertEqual(len(rows),1);self.assertEqual(bytes.fromhex(rows[0]),self.capture.read_bytes())
    self.assertEqual('CANCEL ' in run.stdout,mode!='natural')
 def test_uncertain_cancellation_fails(self):
  for mode in ('ack_only','original_only','abort_reject','submit_reject'):
   with self.subTest(mode=mode):
    run=self.run_mode(mode);self.assertNotEqual(run.returncode,0)
    self.assertEqual('SCAN ' in run.stdout,mode=='original_only')
 def test_deadline(self):
  with tempfile.TemporaryFile() as output:
   proc=subprocess.Popen([str(self.exe),'1','1'],stdin=subprocess.PIPE,stdout=output,stderr=subprocess.PIPE,env=self.env('ack_first'))
   try:
    proc.wait(timeout=5);self.assertEqual(proc.returncode,0)
    output.seek(0);text=output.read().decode();self.assertIn('FINISH timeout',text);self.assertIn('SCAN ',text)
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
    proc.stdin.close();proc.stderr.close()
if __name__=='__main__':unittest.main()
