/* Offline namespace-owner view, independently qualified from device flags.
 * Caller must already own the device lifetime. This acquires no net reference.
 */
#ifndef SC_OWNER_VIEW54_H
#define SC_OWNER_VIEW54_H
#include <linux/netdevice.h>
#if defined(SC_NFT_UKL_54_OFFLINE) == defined(SC_NFT_NATIVE_REFERENCE)
#error "Select exactly one explicit owner ABI profile"
#endif
static inline struct net *sc_dev_net54(const struct net_device *dev)
{
#ifdef SC_NFT_UKL_54_OFFLINE
	return READ_ONCE(*(struct net * const *)((const char *)dev + 1248));
#else
	return dev_net(dev);
#endif
}
#endif
