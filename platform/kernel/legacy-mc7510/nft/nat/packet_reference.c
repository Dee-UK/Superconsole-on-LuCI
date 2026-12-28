/* Compile-only reference observations, never substituted for UKL headers. */
#include <linux/module.h>
#include <linux/skbuff.h>
#include <linux/netfilter.h>
#include <net/netfilter/nf_conntrack.h>
#include <net/netfilter/nf_nat.h>
#include <net/ip_fib.h>
#include <net/flow.h>
#define SZ(t) sizeof(struct t)
#define OF(t,m) offsetof(struct t,m)
const unsigned long sc_packet_layout[] __attribute__((used,section(".sc_packet_layout")))={
 SZ(sk_buff),OF(sk_buff,_nfct),OF(sk_buff,len),OF(sk_buff,data_len),
 OF(sk_buff,network_header),OF(sk_buff,head),OF(sk_buff,data),OF(sk_buff,tail),OF(sk_buff,end),
 SZ(nf_conntrack_tuple),OF(nf_conntrack_tuple,src.u),OF(nf_conntrack_tuple,src.l3num),
 OF(nf_conntrack_tuple,dst),OF(nf_conntrack_tuple,dst.u),OF(nf_conntrack_tuple,dst.protonum),OF(nf_conntrack_tuple,dst.dir),
 SZ(nf_conntrack_tuple_hash),OF(nf_conn,tuplehash),OF(nf_conn,status),OF(nf_conn,ct_net),OF(nf_conn,master),OF(nf_conn,mark),OF(nf_conn,ext),
 SZ(nf_nat_range2),OF(nf_nat_range2,flags),OF(nf_nat_range2,min_addr),OF(nf_nat_range2,max_addr),OF(nf_nat_range2,min_proto),OF(nf_nat_range2,max_proto),OF(nf_nat_range2,base_proto),
 SZ(flowi4),OF(flowi4,flowi4_oif),OF(flowi4,flowi4_scope),OF(flowi4,daddr),
 SZ(fib_result),OF(fib_result,prefix),OF(fib_result,prefixlen),OF(fib_result,type),OF(fib_result,scope),
 OF(fib_result,nhc),OF(fib_result,fi),OF(fib_result,table),OF(fib_result,fa_head),
 OF(fib_info,fib_clntref),OF(fib_info,fib_flags),OF(fib_info,fib_dead),OF(fib_info,fib_scope),OF(fib_info,fib_nhs),OF(fib_info,nh),OF(fib_info,fib_nh),
 OF(fib_nh_common,nhc_dev),OF(fib_nh_common,nhc_oif),SZ(nf_hook_state),OF(nf_hook_state,net),OF(nf_hook_state,in),OF(nf_hook_state,out)
};
