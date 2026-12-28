/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/build_bug.h>
#include <linux/netdevice.h>
#include <linux/sc_ppe_path_before.private.h>

static_assert(sizeof(struct net_device_path) == sizeof(struct sc_ppe_before_path));
static_assert(__alignof__(struct net_device_path) == __alignof__(struct sc_ppe_before_path));
#define SC_PATH_OFFSET(member) \
	static_assert(offsetof(struct net_device_path, member) == \
		      offsetof(struct sc_ppe_before_path, member))
SC_PATH_OFFSET(type);
SC_PATH_OFFSET(dev);
SC_PATH_OFFSET(encap);
SC_PATH_OFFSET(bridge);
SC_PATH_OFFSET(dsa);
SC_PATH_OFFSET(mtk_wdma);
#define SC_PATH_ENUM(member) static_assert((int)member == (int)SC_PPE_BEFORE_##member)
SC_PATH_ENUM(DEV_PATH_ETHERNET);
SC_PATH_ENUM(DEV_PATH_VLAN);
SC_PATH_ENUM(DEV_PATH_BRIDGE);
SC_PATH_ENUM(DEV_PATH_PPPOE);
SC_PATH_ENUM(DEV_PATH_DSA);
SC_PATH_ENUM(DEV_PATH_MTK_WDMA);
static_assert(DEV_PATH_MTK_MDMA == DEV_PATH_MTK_WDMA + 1);
static_assert(sizeof(((struct net_device_path *)0)->mtk_mdma.ntype) == 1);
static_assert(sizeof(((struct net_device_path *)0)->mtk_mdma.chid) == 1);
static_assert(sizeof(((struct net_device_path *)0)->mtk_mdma.ppe_idx) == 1);

/* Read-only compiler facts, not a loaded module or a registration entry point. */
static const unsigned int sc_ppe_path_abi_facts[] __used = {
	sizeof(struct net_device_path), __alignof__(struct net_device_path),
	offsetof(struct net_device_path, dev), offsetof(struct net_device_path, encap),
	sizeof(((struct net_device_path *)0)->mtk_mdma), DEV_PATH_MTK_MDMA,
};
