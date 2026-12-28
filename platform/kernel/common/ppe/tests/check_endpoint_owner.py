#!/usr/bin/env python3
"""Execute independent CCMNI ownership authentication with lifetime boundary models."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
MODEL = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define IS_ENABLED(x) 1
#define READ_ONCE(x) (x)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define EXPORT_SYMBOL_GPL(x)
struct net_device_ops{int tag;};
static const struct net_device_ops ccmni_netdev_ops={1},foreign_ops={2};
struct net_device{const struct net_device_ops *netdev_ops;void *priv;};
static void *netdev_priv(const struct net_device *dev){return dev->priv;}
struct ccmni_ccci_ops{int ccmni_num;};
struct ccmni_instance;
struct ccmni_ctl_block{struct ccmni_ccci_ops *ccci_ops;struct ccmni_instance *ccmni_inst[32];};
struct ccmni_instance{struct net_device *dev;int md_id,index;struct ccmni_ctl_block *ctlb;};
static struct ccmni_ctl_block *ccmni_ctl_blk[1];
static bool med_ready=true;
static bool mtk_ppe_med_ready(void){return med_ready;}
struct eth_pdu_info_t{unsigned char eth_mode,eth_id;};
static struct eth_pdu_info_t eth_pdu;
static struct eth_pdu_info_t get_eth_pdu_info(void){return eth_pdu;}
'''
BODY = r'''
int main(void){
 unsigned cases=0;struct ccmni_ccci_ops ops={32};struct ccmni_ctl_block ctl={.ccci_ops=&ops};struct ccmni_instance instance={.md_id=0,.ctlb=&ctl};struct net_device dev={&ccmni_netdev_ops,&instance},alien={&foreign_ops,&instance};instance.dev=&dev;ccmni_ctl_blk[0]=&ctl;
 for(int count=-2;count<=34;count++)for(int channel=-2;channel<=34;channel++){
  memset(ctl.ccmni_inst,0,sizeof(ctl.ccmni_inst));instance.index=channel;ops.ccmni_num=count;if(channel>=0&&channel<32)ctl.ccmni_inst[channel]=&instance;
  struct mtk_ppe_mdma_endpoint endpoint;memset(&endpoint,0xa5,sizeof(endpoint));int ret=mtk_ppe_ccmni_endpoint(&dev,&endpoint);bool valid=count>=1&&count<=32&&channel>=0&&channel<count;
  if(valid)assert(!ret&&endpoint.ntype==0&&endpoint.channel==channel&&endpoint.channel_count==count&&endpoint.rx_ppe==1);else{struct mtk_ppe_mdma_endpoint zero={0};assert(ret<0&&!memcmp(&endpoint,&zero,sizeof(zero)));}cases++;
 }
 ops.ccmni_num=32;instance.index=7;memset(ctl.ccmni_inst,0,sizeof(ctl.ccmni_inst));ctl.ccmni_inst[7]=&instance;
 for(unsigned kind=0;kind<8;kind++){
  struct mtk_ppe_mdma_endpoint endpoint;memset(&endpoint,0xa5,sizeof(endpoint));const struct net_device *input=&dev;
  switch(kind){case 0:input=NULL;break;case 1:input=&alien;break;case 2:med_ready=false;break;case 3:instance.dev=&alien;break;case 4:instance.md_id=1;break;case 5:ccmni_ctl_blk[0]=NULL;break;case 6:ctl.ccci_ops=NULL;break;case 7:ctl.ccmni_inst[7]=NULL;break;}
  assert(mtk_ppe_ccmni_endpoint(input,&endpoint)<0);struct mtk_ppe_mdma_endpoint zero={0};assert(!memcmp(&endpoint,&zero,sizeof(zero)));cases++;
  med_ready=true;instance.dev=&dev;instance.md_id=0;ccmni_ctl_blk[0]=&ctl;ctl.ccci_ops=&ops;ctl.ccmni_inst[7]=&instance;
 }
 eth_pdu=(struct eth_pdu_info_t){1,7};struct mtk_ppe_mdma_endpoint endpoint;assert(mtk_ppe_ccmni_endpoint(&dev,&endpoint)==-EOPNOTSUPP);cases++;
 eth_pdu.eth_id=8;assert(!mtk_ppe_ccmni_endpoint(&dev,&endpoint));cases++;
 assert(mtk_ppe_ccmni_endpoint(&dev,NULL)==-EINVAL);cases++;
 printf("PASS: %u actual CCMNI-owner scenarios; bounds/controller membership/driver/MED/IP-mode refusal and cleared output; private lifetime models, no hardware\n",cases);
}
'''


def main():
    path = (BASE / 'ccmni/mtk_ppe_mdma_path.h').read_text()
    start = path.index('#define MTK_PPE_MDMA_CHANNELS_MAX')
    end = path.index('\n};', path.index('struct mtk_ppe_mdma_endpoint {')) + 3
    fragment = re.sub(r'^#include .*\n', '', (BASE / 'ccmni/native-endpoint-owner.inc').read_text(), flags=re.M)
    program = MODEL + path[start:end] + fragment + BODY
    flags = ['-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-misleading-indentation', '-Wno-unused-function',
             '-fsanitize=address,undefined', '-fno-omit-frame-pointer']
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    with tempfile.TemporaryDirectory(prefix='sc-ccmni-owner-') as directory:
        root = Path(directory); src = root / 'test.c'; exe = root / 'test'; src.write_text(program)
        subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], env=env, check=True, timeout=30)
        for before, after in (
                ('READ_ONCE(ccmni_ctl_blk[0]) != ctlb', 'false'),
                ('!mtk_ppe_med_ready()', 'false'),
                ('READ_ONCE(ctlb->ccmni_inst[index]) != ccmni', 'false')):
            if before not in program:
                raise ValueError('ownership mutation context differs')
            src.write_text(program.replace(before, after, 1))
            subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
            result = subprocess.run([str(exe)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if not result.returncode:
                raise ValueError('CCMNI ownership mutation survived')
        print('PASS: omitted controller ownership, MED readiness and instance membership mutations rejected')


if __name__ == '__main__':
    main()
