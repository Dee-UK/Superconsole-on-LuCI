#!/usr/bin/env python3
"""Sanitize actual owned CCMNI path code, optionally with pinned native walkers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path)
p.add_argument('--soc', choices=('mt6890','mt6990'))
a = p.parse_args()
if bool(a.tree) != bool(a.soc): p.error('--tree and --soc belong together')
function = runpy.run_path(str(BASE.parents[1]/'mt6890/tests/source_tools.py'))['function']
abi = runpy.run_path(str(BASE/'compat/prepare-path-abi.py'))
common = BASE/'ccmni'
header = (common/'mtk_ppe_mdma_path.h').read_text()
fragment = (common/'native-forward-path.inc').read_text()
# Owned callback is executed directly. Native mode verifies the materialized
# callback/headers and executes both actual kernel walker definitions as well.
native = ''; declarations = '''
enum net_device_path_type {DEV_PATH_ETHERNET, DEV_PATH_VLAN, DEV_PATH_BRIDGE,
 DEV_PATH_PPPOE, DEV_PATH_DSA, DEV_PATH_MTK_WDMA, DEV_PATH_MTK_MDMA};
struct net_device_path {enum net_device_path_type type;const struct net_device *dev;
 union {struct {u16 id;__be16 proto;u8 h_dest[6];} encap;
 struct {enum {DEV_PATH_BR_VLAN_KEEP,DEV_PATH_BR_VLAN_TAG,DEV_PATH_BR_VLAN_UNTAG,
 DEV_PATH_BR_VLAN_UNTAG_HW} vlan_mode;u16 vlan_id;__be16 vlan_proto;} bridge;
 struct {int port;u16 proto;} dsa;
 struct {u8 ntype,chid,ppe_idx;} mtk_mdma;};};
#define NET_DEVICE_PATH_STACK_MAX 5
#define NET_DEVICE_PATH_VLAN_MAX 2
struct net_device_path_stack {int num_paths;struct net_device_path path[5];};
struct net_device_path_ctx {const struct net_device *dev;u8 daddr[6];int num_vlans;};
'''
if a.tree:
    lock = json.loads((common/'source.lock.json').read_text()); row = lock['sources'][a.soc]
    for name, digest in row['read-only'].items():
        if hashlib.sha256((a.tree/name).read_bytes()).hexdigest() != digest:
            raise ValueError('native context differs: '+name)
    network = (a.tree/'include/linux/netdevice.h').read_text()
    declarations = abi['declaration'](network)
    declarations += network[network.index('#define NET_DEVICE_PATH_STACK_MAX'):network.index('enum tc_setup_type')]
    actual = (a.tree/'drivers/misc/mediatek/ccmni/ccmni.c').read_text()
    if function(actual, 'ccmni_native_fill_forward_path') != function(fragment, 'ccmni_native_fill_forward_path'):
        raise ValueError('materialized CCMNI callback differs')
    if (a.tree/'include/linux/mtk_ppe_mdma_path.h').read_text() != header:
        raise ValueError('materialized MDMA header differs')
    dev = (a.tree/'net/core/dev.c').read_text()
    native += dev[dev.index('static struct net_device_path *dev_fwd_path('):dev.index('\nint dev_fill_forward_path(')]
    native += function(dev, 'dev_fill_forward_path')
    nft = (a.tree/row['nft-path-source']).read_text()
    start = nft.index('struct nft_forward_info {'); end = nft.index('\n};',start)+3
    native += nft[start:end]+'\n'+function(nft, 'nft_dev_path_info')

code = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define IS_ENABLED(x) (x)
#define CONFIG_MTK_PPE_MDMA 1
#define READ_ONCE(x) (x)
#define WARN_ON_ONCE(x) (x)
#define ETH_ALEN 6
#define NF_FLOW_TABLE_ENCAP_MAX 2
#define BIT(x) (1U << (x))
typedef uint8_t u8;typedef uint16_t u16;typedef uint16_t __be16;
typedef uint16_t __u16;
struct net_device;
''' + declarations + r'''
struct net_device_ops {int (*ndo_fill_forward_path)(struct net_device_path_ctx *,struct net_device_path *);};
struct net_device {const struct net_device_ops *netdev_ops;void *priv;u8 dev_addr[6];bool ethernet;char name[32];};
struct ccmni_ccci_ops {int ccmni_num;};
struct ccmni_ctl_block {struct ccmni_ccci_ops *ccci_ops;};
struct ccmni_instance {int index,md_id;struct net_device *dev;struct ccmni_ctl_block *ctlb;};
static void *netdev_priv(const struct net_device *d){return d->priv;}
#include <linux/mtk_ppe_mdma_path.h>
''' + fragment + r'''
static const struct net_device_ops ccmni_netdev_ops={.ndo_fill_forward_path=ccmni_native_fill_forward_path};
static const struct net_device_ops foreign_ops={0};
''' + (r'''
enum flow_offload_xmit_type {FLOW_OFFLOAD_XMIT_NEIGH=13,FLOW_OFFLOAD_XMIT_DIRECT=17};
struct nf_flowtable {bool hardware;};
static bool is_zero_ether_addr(const u8 *p){static const u8 zero[6]={0};return !memcmp(p,zero,6);}
static bool nft_is_valid_ether_device(const struct net_device *d){return d&&d->ethernet;}
static bool nf_flowtable_hw_offload(const struct nf_flowtable *f){return f->hardware;}
''' + native if a.tree else '') + r'''
static unsigned cases;
static void empty_path(const struct net_device_path *p){
 struct net_device_path zero;memset(&zero,0,sizeof(zero));assert(!memcmp(p,&zero,sizeof(zero)));
}
int main(void){
 struct ccmni_ccci_ops ops={.ccmni_num=21};struct ccmni_ctl_block ctl={.ccci_ops=&ops};
 struct ccmni_instance instance={.index=7,.md_id=0,.ctlb=&ctl};
 struct net_device d={.netdev_ops=&ccmni_netdev_ops,.priv=&instance,.ethernet=true};
 struct net_device_path_ctx ctx;struct net_device_path path;int ret;
 instance.dev=&d;
 for(int count=-1;count<=34;count++)for(int channel=-2;channel<=257;channel++){
  ops.ccmni_num=count;instance.index=channel;ctx=(struct net_device_path_ctx){.dev=&d};memset(&path,0xa5,sizeof(path));
  ret=ccmni_native_fill_forward_path(&ctx,&path);cases++;
  if(count>0&&count<=32&&channel>=0&&channel<count){assert(ret==0&&!ctx.dev);assert(path.dev==&d);
   assert(path.type==DEV_PATH_MTK_MDMA&&path.mtk_mdma.ntype==0&&path.mtk_mdma.chid==channel&&path.mtk_mdma.ppe_idx==1);
   assert(mtk_ppe_mdma_path_valid(&path));
  }else{assert(ret==-ERANGE&&ctx.dev==&d);empty_path(&path);}
 }
 ops.ccmni_num=21;instance.index=7;
 for(int type=-2;type<=256;type++)for(int ppe=-2;ppe<=256;ppe++){
  struct mtk_ppe_mdma_endpoint e={.ntype=type,.rx_ppe=ppe,.channel=7,.channel_count=21};
  ctx=(struct net_device_path_ctx){.dev=&d};memset(&path,0xa5,sizeof(path));
  ret=mtk_ppe_mdma_path_fill(&ctx,&path,&e);cases++;
  if(type==0&&ppe==1)assert(ret==0&&!ctx.dev);else{assert(ret==-EOPNOTSUPP&&ctx.dev==&d);empty_path(&path);}
 }
 for(int which=0;which<7;which++){
  ctx=(struct net_device_path_ctx){.dev=&d};instance.dev=&d;instance.md_id=0;instance.ctlb=&ctl;ctl.ccci_ops=&ops;d.netdev_ops=&ccmni_netdev_ops;
  if(which==0){ctx.dev=NULL;}
  if(which==1){d.netdev_ops=&foreign_ops;}
  if(which==2){instance.dev=NULL;}
  if(which==3){instance.md_id=1;}
  if(which==4){instance.ctlb=NULL;}
  if(which==5){ctl.ccci_ops=NULL;}
  if(which==6)instance.md_id=-1;
  const struct net_device *before=ctx.dev;memset(&path,0xa5,sizeof(path));
  assert(ccmni_native_fill_forward_path(&ctx,&path)<0&&ctx.dev==before);empty_path(&path);cases++;
 }
 instance.dev=&d;instance.md_id=0;instance.ctlb=&ctl;ctl.ccci_ops=&ops;d.netdev_ops=&ccmni_netdev_ops;
 const char *names[]={"ccmni7","wan","uplink-renamed","not-a-modem-name"};
 for(unsigned i=0;i<sizeof(names)/sizeof(names[0]);i++){
  strcpy(d.name,names[i]);ctx=(struct net_device_path_ctx){.dev=&d};assert(!ccmni_native_fill_forward_path(&ctx,&path));assert(path.mtk_mdma.chid==7);cases++;
 }
 assert(ccmni_native_fill_forward_path(NULL,&path)<0);empty_path(&path);assert(ccmni_native_fill_forward_path(&ctx,NULL)<0);
 struct net_device_path_stack stack={.num_paths=1};stack.path[0]=path;
 ctx=(struct net_device_path_ctx){.dev=&d};assert(!ccmni_native_fill_forward_path(&ctx,&stack.path[0]));
 assert(mtk_ppe_mdma_stack_valid(&stack,2));
 for(int type=-2;type<12;type++){
  struct net_device_path mdma=stack.path[0];stack.num_paths=2;stack.path[0]=(struct net_device_path){.dev=&d,.type=type};stack.path[1]=mdma;
  bool allowed=type==DEV_PATH_VLAN||type==DEV_PATH_PPPOE||type==DEV_PATH_BRIDGE;
  assert(mtk_ppe_mdma_stack_valid(&stack,2)==allowed);stack.num_paths=1;stack.path[0]=mdma;cases++;
 }
 for(int vlans=1;vlans<=4;vlans++){
  struct net_device_path mdma=stack.path[0];stack.num_paths=vlans+1;
  for(int i=0;i<vlans;i++){stack.path[i]=(struct net_device_path){.dev=&d,.type=DEV_PATH_VLAN};}
  stack.path[vlans]=mdma;assert(mtk_ppe_mdma_stack_valid(&stack,2)==(vlans<=2));stack.num_paths=1;stack.path[0]=mdma;cases++;
 }
 for(int mode=DEV_PATH_BR_VLAN_KEEP;mode<=DEV_PATH_BR_VLAN_UNTAG_HW;mode++){
  struct net_device_path mdma=stack.path[0];stack.num_paths=2;stack.path[0]=(struct net_device_path){.dev=&d,.type=DEV_PATH_BRIDGE};stack.path[0].bridge.vlan_mode=mode;stack.path[1]=mdma;
  assert(mtk_ppe_mdma_stack_valid(&stack,2)==(mode==DEV_PATH_BR_VLAN_KEEP||mode==DEV_PATH_BR_VLAN_TAG));stack.num_paths=1;stack.path[0]=mdma;cases++;
 }
 stack.num_paths=NET_DEVICE_PATH_STACK_MAX+1;assert(!mtk_ppe_mdma_stack_valid(&stack,2));
 assert(!mtk_ppe_mdma_stack_valid(NULL,2));
#if HAVE_NATIVE
 stack.num_paths=0;u8 addr[6]={1,2,3,4,5,6};assert(!dev_fill_forward_path(&d,addr,&stack));assert(stack.num_paths==1);
 assert(stack.path[0].type==DEV_PATH_MTK_MDMA&&stack.path[0].mtk_mdma.chid==7);
 struct nf_flowtable ft={.hardware=true};struct nft_forward_info info={.xmit_type=FLOW_OFFLOAD_XMIT_NEIGH};
 nft_dev_path_info(&stack,&info,addr,&ft);assert(info.indev==&d&&info.hw_outdev==&d&&info.outdev==&d);
 assert(info.xmit_type==FLOW_OFFLOAD_XMIT_NEIGH);assert(info.num_encaps==0);cases++;
 for(int kind=0;kind<8;kind++){
  assert(!dev_fill_forward_path(&d,addr,&stack));
  if(kind==0)stack.path[0].mtk_mdma.ntype=1;
  if(kind==1)stack.path[0].mtk_mdma.chid=32;
  if(kind==2)stack.path[0].mtk_mdma.ppe_idx=0;
  if(kind==3)stack.path[0].dev=NULL;
  if(kind>=4){stack.num_paths=2;stack.path[1]=stack.path[0];stack.path[0]=(struct net_device_path){.dev=&d,.type=kind==4?DEV_PATH_ETHERNET:kind==5?DEV_PATH_MTK_WDMA:kind==6?DEV_PATH_DSA:DEV_PATH_MTK_MDMA};}
  info=(struct nft_forward_info){.indev=&d,.outdev=&d,.hw_outdev=&d};
  nft_dev_path_info(&stack,&info,addr,&ft);assert(!info.indev&&!info.outdev&&!info.hw_outdev);cases++;
 }
 for(int vlans=1;vlans<=4;vlans++){
  assert(!dev_fill_forward_path(&d,addr,&stack));struct net_device_path mdma=stack.path[0];stack.num_paths=vlans+1;
  for(int i=0;i<vlans;i++){stack.path[i]=(struct net_device_path){.dev=&d,.type=DEV_PATH_VLAN};stack.path[i].encap.id=100+i;stack.path[i].encap.proto=0x8100;}
  stack.path[vlans]=mdma;info=(struct nft_forward_info){.xmit_type=FLOW_OFFLOAD_XMIT_NEIGH};nft_dev_path_info(&stack,&info,addr,&ft);
  if(vlans<=2){assert(info.indev==&d&&info.hw_outdev==&d&&info.num_encaps==vlans);for(int i=0;i<vlans;i++){assert(info.encap[i].id==100+i);}assert(info.xmit_type==FLOW_OFFLOAD_XMIT_NEIGH);}
  else assert(!info.indev&&!info.outdev&&!info.hw_outdev);
  cases++;
 }
#endif
 printf("PASS: %u endpoint/callback/stack cases; rename-independent channel identity, no truncation/default channel, native terminal path, malformed-prefix refusal; ASan/UBSan; no hardware operation\n",cases);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp); inc = root/'linux'; inc.mkdir()
    (inc/'netdevice.h').write_text('/* declarations provided by the source harness */\n')
    (inc/'errno.h').write_text('#ifndef EINVAL\n#define EINVAL 22\n#endif\n#ifndef ENODEV\n#define ENODEV 19\n#endif\n#ifndef ERANGE\n#define ERANGE 34\n#endif\n#ifndef EOPNOTSUPP\n#define EOPNOTSUPP 95\n#endif\n')
    (inc/'string.h').write_text('#include <string.h>\n')
    (inc/'mtk_ppe_mdma_path.h').write_text(header)
    source = root/'path.c'; source.write_text(code)
    command = [os.environ.get('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror',
               '-fsanitize=address,undefined','-fno-omit-frame-pointer','-DHAVE_NATIVE='+str(int(bool(a.tree))),
               '-I'+str(root),str(source),'-o',str(root/'path')]
    subprocess.run(command,check=True)
    subprocess.run([str(root/'path')],check=True)
    mutations = [
        ('channel bounds', 'endpoint->channel < 0 || endpoint->channel >= endpoint->channel_count',
         'endpoint->channel < -2 || endpoint->channel >= endpoint->channel_count + 1'),
        ('prefix validation', 'if (!found)\n\t\treturn true;', 'if (found)\n\t\treturn true;'),
    ]
    for label, before, after in mutations:
        if header.count(before) != 1: raise ValueError('negative control context differs: '+label)
        (inc/'mtk_ppe_mdma_path.h').write_text(header.replace(before,after,1))
        subprocess.run(command,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        result = subprocess.run([str(root/'path')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if result.returncode == 0: raise ValueError('negative control escaped assertions: '+label)
    (inc/'mtk_ppe_mdma_path.h').write_text(header)
    if code.count('.channel = READ_ONCE(ccmni->index),') != 1: raise ValueError('callback negative-control context differs')
    source.write_text(code.replace('.channel = READ_ONCE(ccmni->index),', '.channel = 1,', 1))
    subprocess.run(command,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    result = subprocess.run([str(root/'path')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if result.returncode == 0: raise ValueError('default-channel negative control escaped assertions')
    print('PASS: channel bounds, default-channel and malformed-prefix negative controls rejected')
