/* Offline, field-specific UKL 5.4 views. This is not a net_device definition.
 * Callers must already own the device's lifetime (RTNL/RCU or a held reference).
 * No registration, hardware writes or unqualified callback-table cast here.
 */
#ifndef SC_DEVICE_VIEW54_H
#define SC_DEVICE_VIEW54_H
#include <linux/netdevice.h>

#if defined(SC_NFT_UKL_54_OFFLINE) == defined(SC_NFT_NATIVE_REFERENCE)
#error "Select exactly one explicit device ABI profile"
#endif

#ifdef SC_NFT_UKL_54_OFFLINE
#define SC_DEV_READ(name, type, member, offset) \
static inline type sc_dev_##name(const struct net_device *dev) \
{ return READ_ONCE(*(type const *)((const char *)dev + (offset))); }
#else
#define SC_DEV_READ(name, type, member, offset) \
static inline type sc_dev_##name(const struct net_device *dev) \
{ return READ_ONCE(dev->member); }
#endif

SC_DEV_READ(flags, unsigned int, flags, 536)
SC_DEV_READ(gflags, unsigned short, gflags, 544)
SC_DEV_READ(operstate, unsigned char, operstate, 548)
SC_DEV_READ(mtu, unsigned int, mtu, 552)
SC_DEV_READ(type, unsigned short, type, 564)
SC_DEV_READ(addr_len, unsigned char, addr_len, 607)
SC_DEV_READ(addr, unsigned char *, dev_addr, 792)
SC_DEV_READ(refptr, int __percpu *, pcpu_refcnt, 1192)
#undef SC_DEV_READ

/* Opaque on purpose: only ndo_get_iflink has a qualified callback offset. */
static inline const void *sc_dev_ops(const struct net_device *dev)
{
#ifdef SC_NFT_UKL_54_OFFLINE
	return READ_ONCE(*(const void * const *)((const char *)dev + 504));
#else
	return READ_ONCE(dev->netdev_ops);
#endif
}

typedef int (*sc_iflink_fn54)(const struct net_device *);
static inline sc_iflink_fn54 sc_dev_iflink_op(const struct net_device *dev)
{
	const void *ops = sc_dev_ops(dev);
	if (!ops)
		return NULL;
#ifdef SC_NFT_UKL_54_OFFLINE
	return READ_ONCE(*(sc_iflink_fn54 const *)((const char *)ops + 480));
#else
	return READ_ONCE(((const struct net_device_ops *)ops)->ndo_get_iflink);
#endif
}

/* Address of an observed node, not permission to traverse without RCU. */
static inline const struct hlist_node *sc_dev_index_node(const struct net_device *dev)
{
#ifdef SC_NFT_UKL_54_OFFLINE
	return (const struct hlist_node *)((const char *)dev + 904);
#else
	return &dev->index_hlist;
#endif
}

/* Same this_cpu operation as stock 5.4, with an explicit pointer view. These
 * functions balance an already-live device; they cannot resurrect a freed one.
 * dev_put is not a final destructor and its decrement need not reach zero.
 */
static inline void sc_dev_hold54(struct net_device *dev)
{
	if (dev)
		this_cpu_inc(*sc_dev_refptr(dev));
}
static inline void sc_dev_put54(struct net_device *dev)
{
	if (dev)
		this_cpu_dec(*sc_dev_refptr(dev));
}
#endif
