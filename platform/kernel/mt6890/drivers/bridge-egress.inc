// SPDX-License-Identifier: GPL-2.0-only
/* The flow walk holds RCU. Recheck the first bridge hop of untagged
 * direct paths. Learning a new port need not bring the old device down.
 * Use normal flow teardown for both software and hardware forwarding.
 */
static bool nf_flow_bridge_moved(const struct flow_offload *flow)
{
	unsigned int dir;

	for (dir = 0; dir < FLOW_OFFLOAD_DIR_MAX; dir++) {
		const struct flow_offload_tuple *tuple = &flow->tuplehash[dir].tuple;
		struct net_device_path_ctx ctx = {};
		struct net_device_path path = {};
		struct net_device *port, *br;

		/* The reverse ingress records encapsulation on this egress. */
		if (tuple->xmit_type != FLOW_OFFLOAD_XMIT_DIRECT ||
		    flow->tuplehash[!dir].tuple.encap_num ||
		    tuple->out.ifidx != tuple->out.hw_ifidx)
			continue;

		port = dev_get_by_index_rcu(nf_ct_net(flow->ct), tuple->out.ifidx);
		if (!port || !netif_is_bridge_port(port))
			continue;

		br = netdev_master_upper_dev_get_rcu(port);
		if (!br || !netif_is_bridge_master(br) || !br->netdev_ops->ndo_fill_forward_path)
			continue;

		ctx.dev = br;
		memcpy(ctx.daddr, tuple->out.h_dest, ETH_ALEN);
		if (br->netdev_ops->ndo_fill_forward_path(&ctx, &path) < 0 || ctx.dev != port)
			return true;
	}

	return false;
}
