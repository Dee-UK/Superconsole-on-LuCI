/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_RESOURCES_H
#define _SC_MTK_PPE_RESOURCES_H

#include <linux/module.h>
#include <linux/netdevice.h>
#include <linux/device.h>

struct mtk_ppe_resource_provider;
struct mtk_ppe_resource_lease;

#define MTK_PPE_RESOURCE_CONTRACT_VERSION 3

/* Resource/lifetime contract v1, independent of SoC register/FOE format.
 * owns_endpoint is a host adapter operation: verify actual ring/port ownership,
 * never infer ownership from a copied path or interface name. flush_dev/quiesce
 * are common-core operations, not authority for a host adapter to write PPE MMIO.
 * Callbacks may sleep, run without the registry mutex, and must not recursively
 * remove their provider or unregister netdevs. flush_dev/quiesce are serialized
 * with each other by the manager and must not acquire RTNL (unregister waits
 * while holding RTNL). quiesce must synchronously drain all common-core flows
 * and stop future backend accesses before returning. No callback may retain a
 * borrowed dev/path pointer. All ops/context are immutable until removal returns.
 */
struct mtk_ppe_resource_ops {
	/* Non-sleeping identity/ownership predicate; flow-worker acquisition calls
	 * it before invoking a fresh native path callback, and again afterwards.
	 * It must authenticate the actual driver's device, not just path values.
	 */
	bool (*owns_endpoint)(void *ctx, const struct net_device *dev,
			      const struct net_device_path *path);
	void (*flush_dev)(void *ctx, const struct net_device *dev);
	void (*quiesce)(void *ctx);
};

struct mtk_ppe_resource_spec {
	struct device *parent;
	struct module *owner; /* NULL only for built-in host/core code */
	const struct mtk_ppe_resource_ops *ops;
	void *ctx;
};

/* This reserves the sole native resource provider. It does not activate PPE,
 * claim MMIO/DMA, program a profile, or override an existing host resource owner.
 * Selection must exclude legacy HNAT; the API refuses legacy-enabled configs.
 */
/* -EAGAIN before successful global notifier initialization or after exit.
 * Built-in initialization follows network core and precedes device probes.
 */
int mtk_ppe_resources_reserve(const struct mtk_ppe_resource_spec *spec,
			      struct mtk_ppe_resource_provider **provider);
/* Process context, without RTNL or any lock needed by an outstanding lease.
 * Blocks new leases, waits for existing ones, then quiesces. Reservation remains
 * exclusive through quiesce. Caller must remove before freeing ctx/ops/parent.
 */
void mtk_ppe_resources_remove(struct mtk_ppe_resource_provider *provider);
/* Built-in-owner fault containment after an unproven DMA stop. Caller has
 * blocked its frontend and all future adapter accesses; no RTNL/backend lock or
 * outstanding lease may be held. Drain users and suppress notifier callbacks,
 * retaining the exclusive reservation and parent reference permanently. There
 * is no software recovery/unquarantine API. Old remove/get APIs retain semantics.
 */
int mtk_ppe_resources_quarantine(struct mtk_ppe_resource_provider *provider);


/* Process context with RTNL held. A fresh native terminal callback must exactly
 * match the supplied route AND host ownership must independently succeed.
 * Release the non-copyable lease before dropping RTNL. It pins dev, provider and
 * host module for a bounded flow-setup operation, never for the lifetime of a flow.
 * A lease is resource validation, not FLOW_CLS_REPLACE or FOE bind authority.
 */
int mtk_ppe_resources_get(const struct net_device_path *path,
			  struct mtk_ppe_resource_lease **lease);
/* Native nftables offload workers do NOT hold RTNL. Their callbacks hold the
 * flowtable block read lock; taking RTNL there can deadlock netdev unregister.
 * Caller holds a live route-device reference and its backend flow mutex, which
 * serializes commit against flush_dev/quiesce. Do not take RTNL. Fresh callback
 * and host ownership are checked under RCU after pinning namespace/index identity.
 * Such callbacks/predicates must not sleep. Put before releasing the flow mutex.
 * Unregister changes reg_state then synchronously flushes under that same mutex:
 * a setup either refuses the unregistering dev or is invalidated before it exits.
 * A lease still does not authorize a hardware bind.
 */
int mtk_ppe_resources_get_flow(const struct net_device_path *path,
			       struct mtk_ppe_resource_lease **lease);
void mtk_ppe_resources_put(struct mtk_ppe_resource_lease *lease);

#endif
