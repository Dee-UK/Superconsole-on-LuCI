/* Compile observations against the actual candidate headers/configuration. */
#include <linux/netdevice.h>
#include <linux/skbuff.h>
#include <linux/netfilter.h>
#include <net/net_namespace.h>
#define O(t,m) offsetof(struct t,m)
const unsigned long sc_shared_fields[] __attribute__((used,section(".sc_shared_fields")))={
 O(net,dev_base_head),O(net_device,dev_list),O(net_device,type),O(net_device,addr_len),O(net_device,dev_addr),O(net_device,mtu),
 O(sk_buff,dev),O(sk_buff,tstamp),O(sk_buff,priority),O(sk_buff,skb_iif),O(sk_buff,mark),O(sk_buff,protocol)
};
const struct sk_buff sc_pkt_type __attribute__((used,section(".sc_pkt_type")))={.pkt_type=7};
const struct sk_buff sc_ignore_df __attribute__((used,section(".sc_ignore_df")))={.ignore_df=1};
const struct sk_buff sc_nf_trace __attribute__((used,section(".sc_nf_trace")))={.nf_trace=1};
const struct sk_buff sc_forwarding_marks __attribute__((used,section(".sc_forwarding_marks")))={.offload_fwd_mark=1,.offload_l3_fwd_mark=1};
const struct sk_buff sc_packet_flags __attribute__((used,section(".sc_packet_flags")))={.pkt_type=7,.ignore_df=1};
