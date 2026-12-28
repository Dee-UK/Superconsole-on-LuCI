// SPDX-License-Identifier: GPL-2.0-only
#include <linux/ip.h>
#include <linux/tcp.h>
#include <linux/tc_act/tc_csum.h>
#include "mtk_ppe_flow_rule.h"

/* Native action masks/values contain the bytes to be written, in host u32
 * storage. Manipulate the actual bytes rather than reversing Ethernet halves.
 */
static int parse_eth(const struct flow_action_entry *act, u8 eth[12], u16 *seen)
{
 u32 word, mask = act->mangle.mask, value = act->mangle.val;
 const u8 *keep = (const u8 *)&mask;
 unsigned int offset = act->mangle.offset, i;
 u16 changed = 0;
 if (offset > 8 || offset % 4 || (value & mask))
  return -EOPNOTSUPP;
 for (i = 0; i < 4; i++) {
  if (!keep[i])
   changed |= 1U << (offset + i);
  else if (keep[i] != 0xff)
   return -EOPNOTSUPP;
 }
 if (!changed || (*seen & changed))
  return -EOPNOTSUPP;
 memcpy(&word, eth + offset, sizeof(word));
 word = (word & mask) | value;
 memcpy(eth + offset, &word, sizeof(word));
 *seen |= changed;
 return 0;
}

static int parse_nat(const struct flow_action_entry *act,
                     struct mtk_ppe_ipv4_tuple *tuple, u8 *seen)
{
 u32 mask = act->mangle.mask, value = act->mangle.val;
 unsigned int offset = act->mangle.offset;
 u8 field;
 if (value & mask)
  return -EOPNOTSUPP;
 switch (act->mangle.htype) {
 case FLOW_ACT_MANGLE_HDR_TYPE_IP4:
  if (mask || (offset != offsetof(struct iphdr, saddr) &&
               offset != offsetof(struct iphdr, daddr)))
   return -EOPNOTSUPP;
  field = offset == offsetof(struct iphdr, saddr) ? BIT(0) : BIT(1);
  if (*seen & field)
   return -EOPNOTSUPP;
  if (field == BIT(0))
   tuple->src = be32_to_cpu((__force __be32)value);
  else
   tuple->dst = be32_to_cpu((__force __be32)value);
  break;
 case FLOW_ACT_MANGLE_HDR_TYPE_TCP:
  if (offset)
   return -EOPNOTSUPP;
  if (mask == ~(__force u32)cpu_to_be32(0xffff0000)) {
   field = BIT(2);
   if (*seen & field)
    return -EOPNOTSUPP;
   tuple->sport = get_unaligned_be16(&value);
  } else if (mask == ~(__force u32)cpu_to_be32(0x0000ffff)) {
   field = BIT(3);
   if (*seen & field)
    return -EOPNOTSUPP;
   tuple->dport = get_unaligned_be16((const u8 *)&value + 2);
  } else {
   return -EOPNOTSUPP;
  }
  break;
 default:
  return -EOPNOTSUPP;
 }
 *seen |= field;
 return 0;
}

int mtk_ppe_flow_rule_parse(const struct flow_cls_offload *flow,
                           struct mtk_ppe_flow_request *result)
{
 const unsigned int checksum = TCA_CSUM_UPDATE_FLAG_IPV4HDR | TCA_CSUM_UPDATE_FLAG_TCP;
 const u64 keys = BIT_ULL(FLOW_DISSECTOR_KEY_META) |
                  BIT_ULL(FLOW_DISSECTOR_KEY_CONTROL) |
                  BIT_ULL(FLOW_DISSECTOR_KEY_BASIC) |
                  BIT_ULL(FLOW_DISSECTOR_KEY_IPV4_ADDRS) |
                  BIT_ULL(FLOW_DISSECTOR_KEY_PORTS) |
                  BIT_ULL(FLOW_DISSECTOR_KEY_TCP);
 struct mtk_ppe_flow_request request = {};
 struct flow_rule *rule;
 struct flow_match_meta meta;
 struct flow_match_control control;
 struct flow_match_basic basic;
 struct flow_match_ipv4_addrs addresses;
 struct flow_match_ports ports;
 struct flow_match_tcp tcp;
 const struct flow_action_entry *act;
 u8 ethernet[12] = {}, nat_seen = 0;
 u16 eth_seen = 0;
 bool csum_seen = false;
 int i, ret;

 if (!flow || !result || flow->command != FLOW_CLS_REPLACE || !flow->cookie ||
     flow->common.chain_index || flow->classid || flow->use_act_stats || !flow->rule)
  return -EINVAL;
 rule = flow->rule;
 if (!rule->match.dissector || !rule->match.key || !rule->match.mask ||
     rule->match.dissector->used_keys != keys ||
     !rule->action.num_entries || rule->action.num_entries > 24)
  return -EOPNOTSUPP;
 if (!flow_action_hw_stats_check(&rule->action, flow->common.extack,
                                  FLOW_ACTION_HW_STATS_DELAYED_BIT))
  return -EOPNOTSUPP;
 flow_rule_match_meta(rule, &meta);
 flow_rule_match_control(rule, &control);
 flow_rule_match_basic(rule, &basic);
 flow_rule_match_ipv4_addrs(rule, &addresses);
 flow_rule_match_ports(rule, &ports);
 flow_rule_match_tcp(rule, &tcp);
 if (meta.mask->ingress_ifindex != -1 || meta.key->ingress_ifindex <= 0 ||
     meta.mask->ingress_iftype || meta.mask->l2_miss ||
     control.mask->addr_type != 0xffff || control.mask->thoff || control.mask->flags ||
     control.key->addr_type != FLOW_DISSECTOR_KEY_IPV4_ADDRS ||
     basic.mask->n_proto != cpu_to_be16(0xffff) || basic.mask->ip_proto != 0xff ||
     basic.mask->padding || basic.key->n_proto != cpu_to_be16(ETH_P_IP) ||
     basic.key->ip_proto != IPPROTO_TCP ||
     addresses.mask->src != cpu_to_be32(0xffffffff) ||
     addresses.mask->dst != cpu_to_be32(0xffffffff) ||
     ports.mask->src != cpu_to_be16(0xffff) || ports.mask->dst != cpu_to_be16(0xffff) ||
     tcp.mask->flags != cpu_to_be16(0x0005) || (tcp.key->flags & tcp.mask->flags))
  return -EOPNOTSUPP;
 request.ingress_ifindex = meta.key->ingress_ifindex;
 request.ipv4.original = (struct mtk_ppe_ipv4_tuple) {
  .src = be32_to_cpu(addresses.key->src), .dst = be32_to_cpu(addresses.key->dst),
  .sport = be16_to_cpu(ports.key->src), .dport = be16_to_cpu(ports.key->dst),
 };
 request.ipv4.translated = request.ipv4.original;
 request.ipv4.channel = -1;
 request.ipv4.vlan = -1;
 /* TOS rewrite, VLAN, PPPoE, tunnels and non-TCP protocols are not part of
  * this first routed Ethernet/cellular request contract. Physical DSCP/ECN
  * preservation is an explicit hardware qualification gate, not inferred
  * from newer NETSYS-v3 keep-bit definitions.
  */
 flow_action_for_each(i, act, &rule->action) {
  if (request.redirect)
   return -EOPNOTSUPP;
  switch (act->id) {
  case FLOW_ACTION_MANGLE:
   if (act->mangle.htype == FLOW_ACT_MANGLE_HDR_TYPE_ETH)
    ret = parse_eth(act, ethernet, &eth_seen);
   else
    ret = parse_nat(act, &request.ipv4.translated, &nat_seen);
   if (ret)
    return ret;
   break;
  case FLOW_ACTION_CSUM:
   if (csum_seen || act->csum_flags != checksum)
    return -EOPNOTSUPP;
   csum_seen = true;
   break;
  case FLOW_ACTION_REDIRECT:
   if (!act->dev)
    return -ENODEV;
   request.redirect = act->dev;
   break;
  default:
   return -EOPNOTSUPP;
  }
 }
 if (!request.redirect || eth_seen != 0x0fff || (nat_seen && !csum_seen))
  return -EOPNOTSUPP;
 memcpy(request.ipv4.dest_mac, ethernet, ETH_ALEN);
 memcpy(request.ipv4.source_mac, ethernet + ETH_ALEN, ETH_ALEN);
 *result = request;
 return 0;
}
