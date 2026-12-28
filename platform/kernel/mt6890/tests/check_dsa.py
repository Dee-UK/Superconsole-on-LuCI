#!/usr/bin/env python3
"""Execute actual native tag/MDIO and owned mixed-MAC boundaries under sanitizers."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
sanitizers=[] if a.no_sanitize else ['-fsanitize=address,undefined','-fno-sanitize-recover=all']
tag=(a.tree/'net/dsa/tag_mtk.c').read_text();mdio=(a.tree/'drivers/net/dsa/mt7530-mdio.c').read_text()
helper=(a.tree/'drivers/misc/mediatek/ethernet/mtk-dsa-datapath.inc').read_text()
mac=(a.tree/'drivers/misc/mediatek/ethernet/mtk_eth_soc.c').read_text()
assert 'mtk_rx_mac_index(MTK_HAS_CAPS' in mac
assert 'mtk_rx_checksum_valid(IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)' in mac
assert 'if (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA))' in mac
# Parsing the switch header for PPE must not enable CPU-side tag stripping.
open_native=mac[mac.index('\tif (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {',mac.index('int mtk_open(')):]
open_native=open_native[:open_native.index('} else if (netdev_uses_dsa(dev))')]
assert 'mtk_m32(eth, MTK_CDMQ_STAG_EN, 0, MTK_CDMQ_IG_CTRL);' in open_native
assert 'mtk_m32(eth, MTK_CDMP_STAG_EN, 0, MTK_CDMP_IG_CTRL);' in open_native
assert 'mtk_w32(eth, 0, MTK_CDMP_EG_CTRL);' in mac
gdm=mac[mac.index('void mtk_gdm_config('):mac.index('int mtk_open(')]
gdm=gdm[gdm.index('\t\tif (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {'):]
gdm=gdm[:gdm.index('\n\t\tmtk_w32(eth, val, MTK_GDMA_FWD_CFG(i));')]
# Execute the actual registration-loop header: auto-assigned eth%d names must
# follow native DT MAC IDs, while the maintained non-DSA order is unchanged.
order_start=mac.index('\tfor (i = IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) ? 0 : MTK_MAX_DEVS - 1;')
order_loop=mac[order_start:mac.index('{',order_start)]
with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/'order.c';exe=Path(tmp)/'order'
    for native in (0,1):
        src.write_text('#include <assert.h>\n#define IS_ENABLED(x) (x)\n#define MTK_MAX_DEVS 2\n'
            f'#define CONFIG_MTK_ETHERNET_DSA {native}\n'
            'int main(void) { int i, next=0, name[2]={-1,-1};\n'+order_loop+
            '{ name[i]=next++; }\nassert(next==2);\n'+
            ('assert(name[0]==0 && name[1]==1);' if native else 'assert(name[0]==1 && name[1]==0);')+'return 0; }\n')
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',*sanitizers,str(src),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
# Native DT construction is outside the legacy scan/mutation branch.
probe=mac[mac.index('static int mtk_probe('):]
assert probe.index('mtk_add_native_dt_macs(') < probe.index('auto_detect_device(')
assert 'depends on NET_DSA_MT7530 = n' in (a.tree/'drivers/net/phy/mtk/mt753x/Kconfig').read_text()
tag_code=tag[tag.index('#define MTK_NAME'):tag.index('static const struct dsa_device_ops')]
mdio_code=mdio[mdio.index('static int\nmt7530_regmap_write'):mdio.index('static void\nmt7530_mdio_regmap_lock')]
prefix=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <arpa/inet.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint16_t __be16;
typedef uint64_t netdev_features_t;
typedef int phy_interface_t;
#define PHY_INTERFACE_MODE_2500BASEX 1
#define PHY_INTERFACE_MODE_1000BASEX 2
#define PHY_INTERFACE_MODE_SGMII 3
#define EINVAL 22
#define IS_ENABLED(x) (x)
#define CONFIG_MT753X_GSW 0
#define CONFIG_NET_DSA_MT7530 1
#define CONFIG_MTK_ETHERNET_DSA 1
#define CONFIG_HW_NAT 0
#define CONFIG_EDMA_RX 0
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) (((~0U)<<(l)) & (~0U>>(31-(h))))
#define MTK_GDMA_SPECIAL_TAG BIT(24)
#define MTK_GDMA_ICS_EN BIT(22)
#define MTK_GDMA_TCS_EN BIT(21)
#define MTK_GDMA_UCS_EN BIT(20)
#define RX_DMA_SPECIAL_TAG BIT(22)
#define RX_DMA_FPORT_SHIFT 19
#define RX_DMA_FPORT_MASK 0xf
#define NETIF_F_CSUM_MASK 3ULL
#define NETIF_F_RXCSUM 4ULL
#define NETIF_F_GSO_MASK 24ULL
#define NETIF_F_LRO 32ULL
#define NETIF_F_HW_VLAN_CTAG_TX 64ULL
#define NETIF_F_HW_VLAN_CTAG_RX 128ULL
#undef htons
#undef ntohs
#if __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define htons(x) ((__be16)__builtin_bswap16((uint16_t)(x)))
#define ntohs(x) ((uint16_t)__builtin_bswap16((__be16)(x)))
#else
#define htons(x) ((__be16)(x))
#define ntohs(x) ((uint16_t)(x))
#endif
#define ETH_P_8021Q 0x8100
#define ETH_P_8021AD 0x88a8
#define unlikely(x) (x)
struct dsa_port {int index;};
struct net_device {struct dsa_port port;int conduit;};
struct mtk_eth {struct net_device *netdev[2];};
static bool netdev_uses_dsa(struct net_device *d){return d->conduit;}
#define pr_info(...) ((void)0)
struct sk_buff {u8 storage[256];u8 *data;unsigned len;u16 protocol;unsigned queue;struct net_device *dev;};
static struct net_device user={.port={.index=0}},other={.port={.index=2}},conduit={.conduit=1};
static int pad_fail;
static int eth_skb_pad(struct sk_buff *s){if(pad_fail){free(s);return -12;}if(s->len<60){memset(s->data+s->len,0,60-s->len);s->len=60;}return 0;}
static struct dsa_port *dsa_user_to_port(struct net_device *d){return &d->port;}
static void skb_set_queue_mapping(struct sk_buff *s,unsigned q){s->queue=q;}
static void skb_push(struct sk_buff *s,unsigned n){assert(s->data-s->storage>=(int)n);s->data-=n;s->len+=n;}
static void dsa_alloc_etype_header(struct sk_buff *s,unsigned n){memmove(s->data,s->data+n,12);}
static u8 *dsa_etype_header_pos_tx(struct sk_buff *s){return s->data+12;}
static bool pskb_may_pull(struct sk_buff *s,unsigned n){return s->len>=n;}
static __be16 *dsa_etype_header_pos_rx(struct sk_buff *s){return (__be16 *)(s->data-2);}
static void skb_pull_rcsum(struct sk_buff *s,unsigned n){assert(s->len>=n);s->data+=n;s->len-=n;}
static void dsa_strip_etype_header(struct sk_buff *s,unsigned n){memmove(s->data-14,s->data-14-n,12);}
static struct net_device *dsa_conduit_find_user(struct net_device *d,int sw,int port){assert(d==&conduit && sw==0);return port==0?&user:port==2?&other:NULL;}
static void dsa_default_offload_fwd_mark(struct sk_buff *s){assert(s->dev);}
struct mii_bus {int (*write)(struct mii_bus *,int,int,u16);int (*read)(struct mii_bus *,int,int);};
struct mdio_device {int addr;};struct mt7530_priv {struct mii_bus *bus;struct mdio_device *mdiodev;};
static int calls,fail_at;static unsigned address,page,regno;static u16 words[3];
static int write_mdio(struct mii_bus *b,int addr,int reg,u16 value){(void)b;assert(addr==31);calls++;if(calls==fail_at)return -517;if(calls==1){assert(reg==31 && value==page);}else{assert((unsigned)reg==(calls==2?regno:16));assert(value==words[calls-2]);}address=addr;return 0;}
static int read_mdio(struct mii_bus *b,int addr,int reg){(void)b;assert(addr==31);calls++;if(calls==fail_at)return -517;assert((unsigned)reg==(calls==2?regno:16));return calls==2?0xabcd:0x1234;}
'''
main=r'''
int main(void){
 /* Execute the actual per-MAC programming branch, including an absent MAC,
  * either conduit, stale parser bits and unchanged legacy behaviour.
  */
 for(unsigned present=0;present<4;present++)for(unsigned ports=0;ports<4;ports++)
 for(unsigned bits=0;bits<2;bits++)for(int i=0;i<2;i++){
  struct net_device devs[2]={{.conduit=!!(ports&1)},{.conduit=!!(ports&2)}};
  struct mtk_eth eth={.netdev={present&1?&devs[0]:NULL,present&2?&devs[1]:NULL}};
  u32 before=bits?0xffffffffU:0x00005005U;
  u32 expected=before;
  if(CONFIG_MTK_ETHERNET_DSA){
   expected &= ~(BIT(24)|BIT(22)|BIT(21)|BIT(20));
   if(eth.netdev[i] && devs[i].conduit)expected |= BIT(24);
  }else if(!i && eth.netdev[0] && devs[0].conduit)expected |= BIT(24);
  assert(program_gdma(&eth,i,before)==expected);
 }
 unsigned cases=0;
 for(unsigned source=0;source<16;source++)for(unsigned special=0;special<2;special++){
  assert(mtk_rx_mac_index(false,true,source<<RX_DMA_FPORT_SHIFT,special?RX_DMA_SPECIAL_TAG:0)==(int)source-1);
  assert(mtk_rx_mac_index(false,false,source<<RX_DMA_FPORT_SHIFT,special?RX_DMA_SPECIAL_TAG:0)==(special?0:(int)source-1));
  assert(mtk_rx_mac_index(true,true,source<<RX_DMA_FPORT_SHIFT,0)==0);cases++;
 }
 assert(cases==32);
 for(unsigned flags=0;flags<16;flags++)for(unsigned bit=0;bit<4;bit++){
  assert(!mtk_rx_checksum_valid(true,flags,1U<<bit));
  assert(mtk_rx_checksum_valid(false,flags,1U<<bit)==!!(flags&(1U<<bit)));
 }
 for(unsigned parser=0;parser<2;parser++)for(unsigned flags=0;flags<16;flags++){
  u32 before=0x8abc1234U | (flags<<20);
  u32 expected=(before&~(BIT(24)|BIT(22)|BIT(21)|BIT(20))) | (parser?BIT(24):0);
  assert(mtk_dsa_gdma_config(before,parser)==expected);
 }
 struct sk_buff *bad=calloc(1,sizeof(*bad));assert(bad);bad->data=bad->storage+40;bad->len=14;bad->protocol=htons(0x0800);
 pad_fail=1;assert(mtk_tag_xmit(bad,&user)==NULL);pad_fail=0;
 struct sk_buff padded={0};padded.data=padded.storage+40;padded.len=14;assert(eth_skb_pad(&padded)==0 && padded.len==60);
 assert(mtk_dsa_pcs_generation(PHY_INTERFACE_MODE_2500BASEX)==1);
 assert(mtk_dsa_pcs_generation(PHY_INTERFACE_MODE_1000BASEX)==0);
 assert(mtk_dsa_pcs_generation(PHY_INTERFACE_MODE_SGMII)==0);
 assert(mtk_dsa_pcs_generation(99)==-EINVAL);
 assert(mtk_dsa_software_features(0xffff)==(0xffff & ~255ULL));
 u8 header[12];for(unsigned i=0;i<12;i++)header[i]=0x40+i;
 for(unsigned port=0;port<6;port++)for(unsigned vlan=0;vlan<3;vlan++){
  struct net_device d={.port={.index=port}};struct sk_buff s={0};s.data=s.storage+40;s.len=64;s.protocol=htons(vlan==1?ETH_P_8021Q:vlan==2?ETH_P_8021AD:0x0800);
  memcpy(s.data,header,12);s.data[12]=0x81;s.data[13]=0;s.data[14]=0xaf;s.data[15]=0xfe;
  assert(mtk_tag_xmit(&s,&d)==&s);assert(s.queue==port);assert(!memcmp(s.data,header,12));
  assert(s.data[12]==vlan && s.data[13]==(1U<<port));
  assert(s.len==(vlan?64:68));assert(s.data[14]==(vlan?0xaf:0));assert(s.data[15]==(vlan?0xfe:0));
 }
 for(unsigned port=0;port<8;port++)for(unsigned vlan=0;vlan<2;vlan++){
  struct sk_buff s={0};u8 expected[24];s.data=s.storage+40;s.len=64;memcpy(s.data,header,12);s.data[12]=0;s.data[13]=port;s.data[14]=0;s.data[15]=0;
  for(unsigned i=0;i<24;i++)expected[i]=i+80;
  if(vlan){expected[0]=0x81;expected[1]=0;expected[2]=0xaf;expected[3]=0xfe;}
  memcpy(s.data+16,expected,24);s.data+=14;s.len-=14;
  struct sk_buff *r=mtk_tag_rcv(&s,&conduit);
  if(port==0 || port==2){assert(r==&s);assert(s.dev==(port==0?&user:&other));assert(!memcmp(s.data-14,header,12));assert(!memcmp(s.data-2,expected,24));}else assert(!r);
 }
 struct sk_buff short_s={0};short_s.data=short_s.storage+40;short_s.len=3;assert(!mtk_tag_rcv(&short_s,&conduit));
 struct mii_bus bus={.write=write_mdio,.read=read_mdio};struct mdio_device md={.addr=31};struct mt7530_priv priv={.bus=&bus,.mdiodev=&md};
 unsigned regs[]={0x781c,0x7000,0x6000,0x5000};
 for(unsigned i=0;i<4;i++)for(unsigned fail=0;fail<=3;fail++){
  page=(regs[i]>>6)&0x3ff;regno=(regs[i]>>2)&15;words[0]=0xabcd;words[1]=0x1234;calls=0;fail_at=fail;
  int ret=mt7530_regmap_write(&priv,regs[i],0x1234abcd);assert(ret==(fail?-517:0));assert(calls==(int)(fail?fail:3));
  calls=0;unsigned value=0xdeadbeef;ret=mt7530_regmap_read(&priv,regs[i],&value);assert(ret==(fail?-517:0));assert(value==(fail?0xdeadbeef:0x1234abcd));assert(calls==(int)(fail?fail:3));
 }
 assert(address==31);return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    program='static u32 program_gdma(struct mtk_eth *eth,int i,u32 val){\n'+gdm+'\nreturn val;\n}\n'
    src=Path(tmp)/'dsa.c';exe=Path(tmp)/'dsa';src.write_text(prefix+helper+program+tag_code+mdio_code+main)
    cmd=['cc','-std=c11','-Wall','-Wextra','-Werror',*sanitizers,str(src),'-o',str(exe)]
    subprocess.run(cmd,check=True);subprocess.run([str(exe)],check=True)
    for native in (0,1):
        for legacy in (0,1):
            for dsa in (0,1):
                text=prefix.replace('#define CONFIG_MTK_ETHERNET_DSA 1',f'#define CONFIG_MTK_ETHERNET_DSA {native}').replace('#define CONFIG_MT753X_GSW 0',f'#define CONFIG_MT753X_GSW {legacy}').replace('#define CONFIG_NET_DSA_MT7530 1',f'#define CONFIG_NET_DSA_MT7530 {dsa}')
                src.write_text(text+helper+program+tag_code+mdio_code+main)
                r=subprocess.run(cmd,capture_output=True)
                assert (r.returncode!=0)==bool(legacy and dsa), r.stderr.decode()
                if not r.returncode:subprocess.run([str(exe)],check=True)
print('PASS: actual MAC registration order (native and legacy); per-MAC GDMA parser selection/fallback and unchanged legacy branch; CPU tag stripping disabled; native MTK tag TX 18/VLAN preservation; RX 16/absent ports/truncation; 32 mixed-MAC routes; 32 native MDIO/error cases; eight ownership/configuration combinations; sanitizers='+str(not a.no_sanitize))
print('Native tag source SHA256:',hashlib.sha256(tag.encode()).hexdigest())
