/* Actual routine control-flow fixture; no DMA, wire-layout or hardware proof. */
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
struct sk_buff { _Alignas(16) unsigned char bytes[128]; unsigned char *data; };
struct lhif_header { unsigned int netif; };
struct ccci_header { unsigned int words[4]; };
struct dpmaif_bat_skb_t { struct sk_buff *skb; };
struct bat { void *bat_skb_ptr; };
struct dpmaif_rx_queue { struct bat bat_req; int pit_dp,cur_chn_idx,index,skb_list,skb_low_mem_idx; };
struct control { unsigned int rx_traffic_monitor[4]; int traffic_info; };
struct eth_pdu_info_t { int eth_mode,eth_id; };
static struct control control,*dpmaif_ctrl=&control;
static struct eth_pdu_info_t eth;
static int pushed,freed,queued,queue_calls,allocated,recycled,notified,hooks,hook_owned;
static int list_ret,alloc_ret,recycle_ret,hook_ret,last_drop,last_channel,history;
static unsigned int cases;
#define CHECK(c) do { if (!(c)) { fprintf(stderr,"fallback fixture failed line %d case %u\n",__LINE__,cases); exit(1); } } while (0)
#define _DPMAIF_MED_SUPPORT_ 1
#define DPMAIF_TRAFFIC_MONITOR_INTERVAL 1
#define IN 0
#define LOW_MEMORY_SKB (-12)
#define DATA_CHECK_FAIL (-5)
#define NOTIFY_RX_PUSH(q) ((void)(q),notified++)
#define CCCI_NORMAL_LOG(...) ((void)0)
static int hook(struct sk_buff *skb,u8 drop,u8 channel)
{ CHECK(skb);hooks++;last_drop=drop;last_channel=channel;if (!drop&&!hook_ret)hook_owned++;return hook_ret; }
static int (*ppe_hook_rx_modem)(struct sk_buff *,u8,u8);
static __attribute__((unused)) struct eth_pdu_info_t get_eth_pdu_info(void) { return eth; }
static void dev_kfree_skb_any(struct sk_buff *skb) { CHECK(skb);freed++; }
static void *skb_push(struct sk_buff *skb,size_t bytes) { pushed++;CHECK(bytes<=32);skb->data-=bytes;return skb->data; }
static void ccci_md_add_log_history(void *info,int dir,int index,struct ccci_header *header,int extra)
{ (void)info;(void)dir;(void)index;(void)extra;CHECK(header);history++; }
static int ccci_skb_to_list(void *list,struct sk_buff *skb)
{ CHECK(list&&skb);queue_calls++;if (!list_ret)queued++;return list_ret; }
static int dpmaif_alloc_med_rx_buf(struct bat *bat,int index,int count,unsigned int slot,int blocking)
{ (void)bat;(void)index;CHECK(count==1&&slot==0&&blocking==1);allocated++;return alloc_ret; }
static int drv_dpamif_med_bat_recycle_cmd(bool wait,unsigned int slot,int count)
{ CHECK(!wait&&slot==0&&count==1);recycled++;return recycle_ret; }

@@ACTUAL_ROUTINE@@

int main(void)
{
 const int allocations[]={0,LOW_MEMORY_SKB,-22};
#ifndef FIRST_OWNER
#define FIRST_OWNER 0
#endif
 for (int channel=0;channel<21;channel++)for (int owner=FIRST_OWNER;owner<4;owner++)
 for (int drop=0;drop<2;drop++)for (int eth_mode=0;eth_mode<2;eth_mode++)
 for (int queue_failure=0;queue_failure<2;queue_failure++)for (int allocation=0;allocation<3;allocation++)
 for (int recycle_failure=0;recycle_failure<2;recycle_failure++) {
  struct sk_buff skb;memset(&skb,0,sizeof(skb));skb.data=skb.bytes+32;
  struct dpmaif_bat_skb_t entry={.skb=&skb};
  struct dpmaif_rx_queue rx={.bat_req={.bat_skb_ptr=&entry},.pit_dp=drop,.cur_chn_idx=channel,.index=1,.skb_low_mem_idx=-1};
  memset(&control,0,sizeof(control));eth.eth_mode=eth_mode;eth.eth_id=channel;
  pushed=freed=queued=queue_calls=allocated=recycled=notified=hooks=hook_owned=history=0;
  ppe_hook_rx_modem=owner?hook:NULL;hook_ret=owner==1?0:owner==2?1:-22;
  list_ret=queue_failure?-28:0;alloc_ret=allocations[allocation];recycle_ret=recycle_failure?-1:0;
  last_drop=last_channel=-1;
  bool active=false;
#ifdef CONFIG_HW_NAT
  active=owner!=0;
#endif
  bool software=!drop&&(!active||hook_ret!=0);
  bool early=software&&list_ret<0;
  int expected=early?list_ret:alloc_ret<0?alloc_ret:recycle_ret<0?DATA_CHECK_FAIL:0;
  int ret=dpmaif_send_med_skb_to_net(&rx,0,1);cases++;
  CHECK(ret==expected);CHECK(pushed==(int)software);CHECK(queue_calls==(int)software);
  CHECK(queued==(int)(software&&!queue_failure));CHECK(freed==drop);
  CHECK(hooks==(int)active);CHECK(hook_owned==(int)(!drop&&active&&hook_ret==0));
  CHECK(allocated==(int)!early);CHECK(recycled==(int)(!early&&alloc_ret>=0));
  CHECK(notified==(int)(!early&&alloc_ret==LOW_MEMORY_SKB));
  CHECK(rx.skb_low_mem_idx==(notified?0:-1));
  CHECK((entry.skb==NULL)==!early);CHECK(history==(int)software);
  CHECK(control.rx_traffic_monitor[rx.index]==(unsigned int)software);
  if (software)CHECK(((struct lhif_header *)skb.data)->netif==(unsigned int)channel);
  if (active) {
   CHECK(last_drop==drop);
   int expected_channel=drop?255:channel;
#ifdef _DPMAIF_GEN98_CODA_V2
   if (!drop&&eth_mode)expected_channel|=0x80;
#endif
   CHECK(last_channel==expected_channel);
  }
 }
 printf("PASS %u actual native MED RX ownership/fallback cases\n",cases);
 return 0;
}
