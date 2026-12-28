#!/usr/bin/env python3
"""Execute the actual native MAC adapter against explicit register/driver models.

No production source is reimplemented. Only kernel primitives, MMIO and the
already separately tested host frontend are substituted. This is not hardware
qualification or a substitute for both native driver compiler gates.
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
PRELUDE = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
typedef uint8_t u8;
typedef uint64_t u64;
#define ETH_GSTRING_LEN 32
#define __iomem
#define IS_ENABLED(x) 1
#define IS_REACHABLE(x) 1
#define DSA_TAG_PROTO_MTK 1
#define GENMASK(h,l) ((UINT32_MAX>>(31-(h))) & (UINT32_MAX<<(l)))
#define NETIF_F_HW_TC (1ULL<<20)
#define MTK_HW_INIT 0
#define MTK_GMAC3_ID 2
#define MTK_GDMA_TO_PDMA 0
/* Deliberately retain the unparenthesized BSP argument: compound callers
 * must not silently become safe through a different test macro. */
#define MTK_GDMA_FWD_CFG(id) (0x500 + (id * 0x1000))
#define READ_ONCE(x) (x)
#define SC_NATIVE_SOC_ID MTK_PPE_NATIVE_MT6890
#define SC_NATIVE_SOC_COMPAT "mediatek,test-eth"
#define SC_NATIVE_DMA_DOMAIN_VALID(eth) ((eth)->dma_valid)
#define SC_NATIVE_HOST_ADMISSIBLE(eth) ((eth)->admissible)
#define spin_lock_irqsave(lock, flags) do {(flags)=0; assert(!*(lock)); *(lock)=1;} while(0)
#define spin_unlock_irqrestore(lock, flags) do {(void)(flags); assert(*(lock)); *(lock)=0;} while(0)
#define dev_warn(...) ((void)0)
#define dev_warn_ratelimited(...) ((void)0)
enum tc_setup_type {TC_SETUP_FT,TC_SETUP_BLOCK};
struct device {void *of_node;};
struct regmap {int unused;};
struct net_device_ops {int unused;};
struct net_device {const struct net_device_ops *netdev_ops;void *priv;bool dsa;struct dsa_port *user;unsigned long long features,hw_features;};
struct dsa_tag_driver {int proto;};
struct dsa_switch {struct dsa_port *ports[8];unsigned n;};
struct dsa_port {struct dsa_switch *ds;struct dsa_port *cpu_dp;struct net_device *conduit;const struct dsa_tag_driver *tag_ops;void *lag;int index;};
#define dsa_switch_for_each_user_port(p,s) for(unsigned _i=0;_i<(s)->n&&((p)=(s)->ports[_i]);_i++)
static bool dsa_user_dev_check(const struct net_device *d){return d->user!=NULL;}
static struct dsa_port *dsa_port_from_netdev(struct net_device *d){assert(d->user);return d->user;}
static struct net_device *dsa_port_to_conduit(const struct dsa_port *p){return p->conduit;}
struct mtk_eth;
struct mtk_mac {struct mtk_eth *hw;int id;};
struct resource {size_t size;};
struct mtk_ppe_native_eth {int unused;};
struct mtk_eth {struct device *dev;void *base;struct regmap *ethsys;unsigned long state;unsigned dma_refcnt;bool dma_valid,admissible;int page_lock;struct net_device *netdev[3];struct mtk_mac *mac[3];struct mtk_ppe_native_eth *native_ppe;};
static void *netdev_priv(const struct net_device *d){return d->priv;}
static bool netdev_uses_dsa(const struct net_device *d){return d->dsa;}
static bool test_bit(unsigned bit,const unsigned long *state){return !!(*state&(1UL<<bit));}
static unsigned refcount_read(unsigned *p){return *p;}
static bool of_device_is_compatible(void *node,const char *s){(void)s;return node==(void*)1;}
static size_t resource_size(struct resource *r){return r->size;}
static u32 registers[2];static unsigned reads,writes;static bool write_fault;
static unsigned register_index(unsigned reg){u32 first=MTK_GDMA_FWD_CFG(0),last=MTK_GDMA_FWD_CFG(1);assert(reg<0x10000&&!(reg%4));if(reg==first)return 0;assert(reg==last);return 1;}
static u32 mtk_r32(struct mtk_eth *e,unsigned reg){assert(e->page_lock);unsigned index=register_index(reg);reads++;return registers[index];}
static void mtk_w32(struct mtk_eth *e,u32 value,unsigned reg){assert(e->page_lock);unsigned index=register_index(reg);writes++;if(!write_fault)registers[index]=value;}
static unsigned attaches,revokes,stops,owner_puts,setups,old_setups;
static struct mtk_ppe_native_eth fake_host;
static int mtk_eth_setup_tc(struct net_device *d,enum tc_setup_type t,void *v){(void)d;(void)t;(void)v;old_setups++;return 99;}
'''
STUBS = r'''
int mtk_ppe_native_eth_create(const struct mtk_ppe_native_eth_spec *s,struct mtk_ppe_native_eth **out){assert(s->fe_bytes==0x10000&&s->ctx&&s->dev&&s->ops);attaches++;*out=&fake_host;return 0;}
int mtk_ppe_native_eth_setup(struct mtk_ppe_native_eth *h,struct net_device *d,enum tc_setup_type t,void *v){(void)d;(void)t;(void)v;setups++;return h?17:-EOPNOTSUPP;}
int mtk_ppe_native_eth_revoke(struct mtk_ppe_native_eth *h){if(h)revokes++;return 0;}
int mtk_ppe_native_eth_pause(struct mtk_ppe_native_eth *h){return mtk_ppe_native_eth_revoke(h);}
int mtk_ppe_native_eth_resume(struct mtk_ppe_native_eth *h){(void)h;return 0;}
int mtk_ppe_native_eth_stop(struct mtk_ppe_native_eth *h){if(h)stops++;return 0;}
void mtk_ppe_native_eth_put(struct mtk_ppe_native_eth *h){if(h)owner_puts++;}
'''
BODY = r'''
int main(void){
 unsigned cases=0;struct device parent={.of_node=(void*)1};struct regmap map={0};
 struct mtk_eth eth={.dev=&parent,.base=(void*)1,.ethsys=&map,.state=1,.dma_refcnt=1,.dma_valid=true,.admissible=true};
 struct mtk_mac mac[3];struct net_device dev[3];
 for(unsigned i=0;i<3;i++){mac[i]=(struct mtk_mac){&eth,(int)i};dev[i]=(struct net_device){.netdev_ops=&mtk_netdev_ops,.priv=&mac[i]};eth.netdev[i]=&dev[i];eth.mac[i]=&mac[i];}
 for(unsigned port=0;port<2;port++){
  assert(sc_native_ethernet_port(&eth,&dev[port])==(int)port+1);cases++;
  for(unsigned value=0;value<256;value++){
   u32 original=(value*0x01010101U)&~SC_NATIVE_UNICAST_MASK;
   registers[port]=original;struct mtk_ppe_eth_route_state route={0};unsigned before=writes;
   assert(!sc_native_ethernet_validate_route(&eth,&dev[port])&&writes==before);cases++;
   assert(!sc_native_ethernet_route(&eth,&dev[port],true,&route)&&route.active&&route.saved_unicast==0);cases++;
   assert(registers[port]==(original|SC_NATIVE_UNICAST_PPE0));cases++;
   /* Independent register-class oracle: MediaTek's public U-Boot header,
    * drivers/net/mtk_eth/mtk_eth.h at626cdca5b68acdc72d2533e2ed2306c06f296725,
    * defines MYMAC_DP_S12, BC_DP_S8, MC_DP_S4 and UN_DP_S0. Do not derive
    * these checks from the adapter mask that originally missed other unicast. */
   assert(((registers[port]>>12)&15)==3 && (registers[port]&15)==3);cases++;
   assert(((registers[port]>>8)&15)==((original>>8)&15));cases++;
   assert(((registers[port]>>4)&15)==((original>>4)&15));cases++;
   before=writes;assert(!sc_native_ethernet_route(&eth,&dev[port],true,&route)&&writes==before);cases++;
   /* Broadcast and an upper field may change while both unicast classes are owned. */
   registers[port]^=0x80000100U;original^=0x80000100U;
   assert(!sc_native_ethernet_route(&eth,&dev[port],false,&route)&&!route.active&&registers[port]==original);cases++;
   before=reads;assert(!sc_native_ethernet_route(&eth,&dev[port],false,&route)&&reads==before);cases++;
  }
  for(unsigned kind=0;kind<2;kind++)for(unsigned selector=1;selector<16;selector++){
   registers[port]=selector<<(kind?0:12);struct mtk_ppe_eth_route_state route={0};unsigned before=writes;
   assert(sc_native_ethernet_validate_route(&eth,&dev[port])==-EBUSY);cases++;
   assert(sc_native_ethernet_route(&eth,&dev[port],true,&route)==-EBUSY&&!route.active&&writes==before);cases++;
  }
  registers[port]=0;struct mtk_ppe_eth_route_state route={0};write_fault=true;
  assert(sc_native_ethernet_route(&eth,&dev[port],true,&route)==-EIO&&route.active);cases++;
  write_fault=false;assert(!sc_native_ethernet_route(&eth,&dev[port],false,&route)&&!route.active);cases++;
  assert(!sc_native_ethernet_route(&eth,&dev[port],true,&route));write_fault=true;
  assert(sc_native_ethernet_route(&eth,&dev[port],false,&route)==-EIO&&route.active);cases++;
  write_fault=false;registers[port]=7<<12;unsigned before=writes;
  assert(sc_native_ethernet_route(&eth,&dev[port],false,&route)==-EBUSY&&route.active&&writes==before);cases++;
  registers[port]=SC_NATIVE_UNICAST_PPE0;assert(!sc_native_ethernet_route(&eth,&dev[port],false,&route));
  dev[port].dsa=true;
  assert(sc_native_ethernet_port(&eth,&dev[port])==(int)port+1);
  assert(sc_native_ethernet_tag(&eth,&dev[port])==-EOPNOTSUPP);
  struct dsa_switch ds={0},other_ds={0};struct dsa_tag_driver tag={DSA_TAG_PROTO_MTK};
  struct dsa_port cpu={.ds=&ds,.tag_ops=&tag},user={.ds=&ds,.cpu_dp=&cpu,.conduit=&dev[port],.index=0};
  struct net_device lan={.user=&user,.features=NETIF_F_HW_TC};ds.ports[0]=&user;ds.n=1;
  dev[port].features|=NETIF_F_HW_TC;
  assert(sc_native_ethernet_port(&eth,&lan)==(int)port+1);
  for(int bit=0;bit<8;bit++){user.index=bit;assert(sc_native_ethernet_tag(&eth,&lan)==(1<<bit));cases++;}user.index=0;
  user.index=8;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);user.index=0;
  user.lag=(void*)1;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);user.lag=NULL;
  user.ds=&other_ds;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);user.ds=&ds;
  tag.proto=2;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);tag.proto=DSA_TAG_PROTO_MTK;
  ds.ports[1]=&user;ds.n=2;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);ds.n=1;
  dev[port].features&=~NETIF_F_HW_TC;assert(sc_native_ethernet_tag(&eth,&lan)==-EOPNOTSUPP);dev[port].features|=NETIF_F_HW_TC;
  registers[port]=0;struct mtk_ppe_eth_route_state dsa_route={0};
  assert(!sc_native_ethernet_validate_route(&eth,&lan));
  assert(!sc_native_ethernet_route(&eth,&lan,true,&dsa_route)&&registers[port]==SC_NATIVE_UNICAST_PPE0);
  assert(!sc_native_ethernet_route(&eth,&lan,false,&dsa_route)&&registers[port]==0);
  dev[port].dsa=false;cases+=11;
  eth.netdev[port]=NULL;assert(!sc_native_ethernet_port(&eth,&dev[port]));eth.netdev[port]=&dev[port];cases++;
  eth.mac[port]=NULL;assert(!sc_native_ethernet_port(&eth,&dev[port]));eth.mac[port]=&mac[port];cases++;
 }
 assert(!sc_native_ethernet_port(&eth,&dev[2])&&!sc_native_ethernet_port(&eth,NULL));cases++;
 struct mtk_ppe_eth_route_state route={0};unsigned before=reads;
 eth.dma_refcnt=0;assert(sc_native_ethernet_route(&eth,&dev[0],true,&route)==-ENODEV&&reads==before);eth.dma_refcnt=1;cases++;
 eth.state=0;assert(!sc_native_ethernet_ready(&eth));eth.state=1;cases++;
 eth.dma_valid=false;assert(!sc_native_ethernet_ready(&eth));eth.dma_valid=true;cases++;
 struct resource resource={0x10000};
 eth.admissible=false;sc_native_eth_attach(&eth,&resource);assert(!attaches);eth.admissible=true;cases++;
 sc_native_eth_attach(&eth,NULL);assert(!attaches);cases++;
 parent.of_node=(void*)2;sc_native_eth_attach(&eth,&resource);assert(!attaches);cases++;
 assert(sc_native_eth_setup_tc(&dev[0],TC_SETUP_BLOCK,NULL)==(SC_NATIVE_HAS_OLD_TC?99:-EOPNOTSUPP));cases++;
 parent.of_node=(void*)1;sc_native_eth_features(&eth,&dev[0]);assert((dev[0].hw_features&NETIF_F_HW_TC)&&(dev[0].features&NETIF_F_HW_TC));cases++;
 sc_native_eth_attach(&eth,&resource);assert(attaches==1&&eth.native_ppe==&fake_host);cases++;
 assert(sc_native_eth_setup_tc(&dev[0],TC_SETUP_FT,NULL)==17&&setups==1);cases++;
 sc_native_eth_revoke(&eth);sc_native_eth_shutdown(&eth);sc_native_eth_detach(&eth);assert(revokes==1&&stops==1&&owner_puts==1&&!eth.native_ppe);cases++;
 u8 names[MTK_NATIVE_STAT_COUNT*ETH_GSTRING_LEN];sc_native_eth_stat_strings(names);
 for(unsigned i=0;i<MTK_NATIVE_STAT_COUNT;i++){assert(names[i*ETH_GSTRING_LEN]&&memchr(names+i*ETH_GSTRING_LEN,0,ETH_GSTRING_LEN));cases++;}
 assert(!eth.page_lock);printf("PASS: %u actual native Ethernet adapter scenarios; SoC host layout %d; explicit register/driver models, no hardware\n",cases,SC_NATIVE_HAS_OLD_TC);
}
'''

INVALID_REGISTER_BODY = r'''
int main(void){
 struct device parent={.of_node=(void*)1};
 struct mtk_eth eth={.dev=&parent,.state=1,.dma_refcnt=1,.dma_valid=true};
 struct mtk_mac mac[2];struct net_device dev[2];
 for(unsigned i=0;i<2;i++){
  mac[i]=(struct mtk_mac){&eth,(int)i};
  dev[i]=(struct net_device){.netdev_ops=&mtk_netdev_ops,.priv=&mac[i]};
  eth.netdev[i]=&dev[i];eth.mac[i]=&mac[i];
  struct mtk_ppe_eth_route_state route={0};
  assert(sc_native_ethernet_validate_route(&eth,&dev[i])==-EINVAL);
  assert(sc_native_ethernet_route(&eth,&dev[i],true,&route)==-EINVAL);
  assert(!route.active&&!eth.page_lock&&!reads&&!writes);
 }
 puts("PASS: invalid GDMA register refused before lock/MMIO on both authenticated MACs");
}
'''


def without_includes(text):
    return '\n'.join(line for line in text.splitlines() if not line.startswith('#include')) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-sanitize', action='store_true')
    parser.add_argument('--native-header', type=Path,
                        help='use the GDMA macro from the actual pinned native driver header')
    args = parser.parse_args()
    prelude = PRELUDE
    if args.native_header:
        raw = args.native_header.read_bytes()
        logical = re.sub(r'\\\r?\n', '', raw.decode())
        rows = re.findall(r'^#define[ \t]+MTK_GDMA_FWD_CFG[^\n]*', logical, re.M)
        if len(rows) != 1:
            raise ValueError('native GDMA macro must have one definition after line splicing')
        prelude = re.sub(r'^#define MTK_GDMA_FWD_CFG[^\n]*', lambda _: rows[0], prelude, flags=re.M)
        print('Native Ethernet header SHA256: ' + hashlib.sha256(raw).hexdigest(), flush=True)
    header = without_includes((BASE / 'host/mtk_ppe_native_eth.h').read_text())
    adapter = without_includes((BASE / 'host/native-ethernet-adapter.inc').read_text())
    for old_tc in (0, 1):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'adapter.c'
            prefix = prelude + f'\n#define SC_NATIVE_HAS_OLD_TC {old_tc}\n' + header + STUBS
            source.write_text(prefix + adapter + BODY)
            flags = [] if args.no_sanitize else ['-fsanitize=address,undefined', '-fno-sanitize-recover=all']
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-g', *flags,
                            str(source), '-o', str(root / 'adapter')], check=True)
            subprocess.run([str(root / 'adapter')], check=True)
            # The old own-MAC-only selector must fail the independent class
            # oracle even though its own internally derived mask checks pass.
            unicast = '#define SC_NATIVE_UNICAST_MASK (GENMASK(15, 12) | GENMASK(3, 0))'
            destination = '#define SC_NATIVE_UNICAST_PPE0 ((3U << 12) | 3U)'
            if adapter.count(unicast) != 1 or adapter.count(destination) != 1:
                raise ValueError('shared GDMA unicast selectors differ')
            own_only = adapter.replace(unicast, '#define SC_NATIVE_UNICAST_MASK GENMASK(15, 12)').replace(destination, '#define SC_NATIVE_UNICAST_PPE0 (3U << 12)')
            source.write_text(prefix + own_only + BODY)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-g', *flags,
                            str(source), '-o', str(root / 'own-only-adapter')], check=True)
            result = subprocess.run([str(root / 'own-only-adapter')], capture_output=True)
            if result.returncode == 0:
                raise ValueError('own-MAC-only route passed independent GDMA class oracle')
            print('PASS: own-MAC-only mutation rejected; both unicast classes routed, broadcast/multicast preserved', flush=True)
            anchor = 'MTK_GDMA_FWD_CFG((port - 1))'
            if adapter.count(anchor) != 1:
                raise ValueError('native GDMA conversion must have one shared implementation')
            unsafe = adapter.replace(anchor, 'MTK_GDMA_FWD_CFG(port - 1)')
            # Reproduce the observed unparenthesized BSP expansion even when
            # another family's native header correctly groups its parameter.
            mutation_prefix = PRELUDE + f'\n#define SC_NATIVE_HAS_OLD_TC {old_tc}\n' + header + STUBS
            source.write_text(mutation_prefix + unsafe + BODY)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-g', *flags,
                            str(source), '-o', str(root / 'unsafe-adapter')], check=True)
            result = subprocess.run([str(root / 'unsafe-adapter')], capture_output=True)
            if result.returncode == 0:
                raise ValueError('unfixed compound GDMA argument passed the actual adapter model')
            print('PASS: observed compound-argument GDMA mutation rejected; register oracle uses native constant-index banks', flush=True)
            source.write_text(mutation_prefix + unsafe + INVALID_REGISTER_BODY)
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-g', *flags,
                            str(source), '-o', str(root / 'invalid-register')], check=True)
            subprocess.run([str(root / 'invalid-register')], check=True)


if __name__ == '__main__':
    main()
