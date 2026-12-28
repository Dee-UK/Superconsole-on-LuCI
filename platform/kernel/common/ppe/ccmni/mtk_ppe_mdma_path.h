/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_MDMA_PATH_H
#define _SC_MTK_PPE_MDMA_PATH_H

#include <linux/errno.h>
#include <linux/netdevice.h>
#include <linux/string.h>

/* B-PPE-01 terminal metadata v1, derived from both pinned CCMNI sources.
 * A path describes a route; it never authorizes a hardware entry or ring access.
 * The eventual host adapter must independently validate owned resources.
 */
#define MTK_PPE_MDMA_CHANNELS_MAX 32
#define MTK_PPE_MDMA_MODEM_TYPE 0
#define MTK_PPE_MDMA_RX_PPE 1

struct mtk_ppe_mdma_endpoint {
	int ntype;
	int channel;
	int channel_count;
	int rx_ppe;
};

static inline bool mtk_ppe_mdma_path_valid(const struct net_device_path *path)
{
	return path && path->dev && path->type == DEV_PATH_MTK_MDMA &&
		path->mtk_mdma.ntype == MTK_PPE_MDMA_MODEM_TYPE &&
		path->mtk_mdma.chid < MTK_PPE_MDMA_CHANNELS_MAX &&
		path->mtk_mdma.ppe_idx == MTK_PPE_MDMA_RX_PPE;
}

/* Reject a malformed MDMA stack before the native walker dereferences its
 * prefix. A terminal hop must not salvage an unknown/overflowing earlier hop.
 * Stacks without MDMA retain their existing native handling.
 */
static inline bool
mtk_ppe_mdma_stack_valid(const struct net_device_path_stack *stack,
			 unsigned int encap_max)
{
	unsigned int encaps = 0;
	bool found = false;
	int i;

	if (!stack || stack->num_paths <= 0 ||
	    stack->num_paths > NET_DEVICE_PATH_STACK_MAX)
		return false;
	for (i = 0; i < stack->num_paths; i++) {
		if (stack->path[i].type != DEV_PATH_MTK_MDMA)
			continue;
		if (found || i != stack->num_paths - 1 ||
		    !mtk_ppe_mdma_path_valid(&stack->path[i]))
			return false;
		found = true;
	}
	if (!found)
		return true;
	if (!encap_max || encap_max > NET_DEVICE_PATH_STACK_MAX)
		return false;
	for (i = 0; i < stack->num_paths - 1; i++) {
		const struct net_device_path *path = &stack->path[i];

		if (!path->dev)
			return false;
		switch (path->type) {
		case DEV_PATH_VLAN:
		case DEV_PATH_PPPOE:
			if (++encaps > encap_max)
				return false;
			break;
		case DEV_PATH_BRIDGE:
			switch (path->bridge.vlan_mode) {
			case DEV_PATH_BR_VLAN_KEEP:
				break;
			case DEV_PATH_BR_VLAN_TAG:
				if (++encaps > encap_max)
					return false;
				break;
			case DEV_PATH_BR_VLAN_UNTAG_HW:
				if (!encaps)
					return false;
				break;
			case DEV_PATH_BR_VLAN_UNTAG:
				if (!encaps)
					return false;
				encaps--;
				break;
			default:
				return false;
			}
			break;
		default:
			return false;
		}
	}
	return true;
}

static inline int
mtk_ppe_mdma_path_fill(struct net_device_path_ctx *ctx,
		       struct net_device_path *path,
		       const struct mtk_ppe_mdma_endpoint *endpoint)
{
	if (!path)
		return -EINVAL;
	memset(path, 0, sizeof(*path));
	if (!ctx || !ctx->dev || !endpoint)
		return -EINVAL;
	if (endpoint->ntype != MTK_PPE_MDMA_MODEM_TYPE ||
	    endpoint->rx_ppe != MTK_PPE_MDMA_RX_PPE)
		return -EOPNOTSUPP;
	if (endpoint->channel_count <= 0 ||
	    endpoint->channel_count > MTK_PPE_MDMA_CHANNELS_MAX ||
	    endpoint->channel < 0 || endpoint->channel >= endpoint->channel_count)
		return -ERANGE;

	path->type = DEV_PATH_MTK_MDMA;
	path->dev = ctx->dev;
	path->mtk_mdma.ntype = endpoint->ntype;
	path->mtk_mdma.chid = endpoint->channel;
	path->mtk_mdma.ppe_idx = endpoint->rx_ppe;
	ctx->dev = NULL;
	return 0;
}
#endif
