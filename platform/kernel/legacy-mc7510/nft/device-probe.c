/* Compiler reference only: never loaded or executed against a device. */
#include <linux/netdevice.h>
#include "device_view54.h"
#include "owner_view54.h"

unsigned short sc_probe_type(const struct net_device *dev)
{
	return sc_dev_type(dev);
}

struct net *sc_probe_owner(const struct net_device *dev)
{
	return sc_dev_net54(dev);
}

const unsigned long sc_device_layout[] __attribute__((section(".sc_device_layout"), used)) = {
	offsetof(struct net_device, type),
	offsetof(struct net_device, nd_net.net),
	sizeof(((struct net_device *)0)->type),
	sizeof(((struct net_device *)0)->nd_net.net),
};
