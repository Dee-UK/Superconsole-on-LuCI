/* Compile-only field probe. No module entry, device contact or runtime mutation. */
#include <linux/stddef.h>
#include <linux/types.h>
#include <net/net_namespace.h>
#include <net/netns/generic.h>
#include <net/netns/nftables.h>

const u64 sc_nft_namespace_layout[] __attribute__((section(".sc_nft_layout"))) = {
	sizeof(struct netns_nftables), sizeof(struct pernet_operations),
	offsetof(struct pernet_operations, init), offsetof(struct pernet_operations, exit),
	offsetof(struct pernet_operations, id), offsetof(struct pernet_operations, size),
	offsetof(struct net, gen),
};

void *sc_nft_generic_probe(const struct net *net, unsigned int id)
{
	return net_generic(net, id);
}
