/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_FLOW_RULE_H
#define _SC_MTK_PPE_FLOW_RULE_H
#include <linux/mtk_ppe_ipv4.h>
#include <net/flow_offload.h>

/* Parsed native nftables request; no packet observation grants this authority.
 * The redirect device is borrowed from the rule for the duration of its callback.
 * The caller must take a reference before retaining it, authenticate both native
 * endpoints and fill the port/channel fields under the backend flow mutex.
 */
struct mtk_ppe_flow_request {
 struct mtk_ppe_ipv4_rule ipv4;
 int ingress_ifindex;
 struct net_device *redirect;
};
int mtk_ppe_flow_rule_parse(const struct flow_cls_offload *flow,
                           struct mtk_ppe_flow_request *result);
#endif
