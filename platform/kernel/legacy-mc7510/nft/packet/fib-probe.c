/* SPDX-License-Identifier: GPL-2.0-only */
/* Compile the actual prepared inline consumer, never a reconstructed body. */
#include <net/netfilter/nft_fib.h>
int sc_fib_loopback54(const struct sk_buff *skb, const struct net_device *dev)
{
	return nft_fib_is_loopback(skb, dev);
}
const unsigned long sc_fib_constants[] __attribute__((used,section(".sc_fib_constants"))) = {
	offsetof(struct net_device, flags), IFF_LOOPBACK, PACKET_HOST
};
