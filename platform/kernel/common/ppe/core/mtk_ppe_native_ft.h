/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_NATIVE_FT_H
#define _SC_MTK_PPE_NATIVE_FT_H
#include <linux/netdevice.h>
#include <net/pkt_cls.h>

struct mtk_ppe_native_flow;
struct mtk_ppe_native_flow_status;
struct mtk_ppe_native_ft;
/* Internal native FT frontend v2. One built-in host owns the engine. The host
 * authenticates its actual Ethernet netdevs; interface names are not identity.
 * No operation may recursively enter the frontend from an engine/host callback.
 */
struct mtk_ppe_native_ft_ops {
 bool (*is_ethernet)(void *ctx, const struct net_device *dev);
};
/* Engine ownership transfers only on success. No callback is registered here. */
int mtk_ppe_native_ft_create(struct mtk_ppe_native_flow *engine,
                            const struct mtk_ppe_native_ft_ops *ops, void *ctx,
                            struct mtk_ppe_native_ft **result);
/* Called by the authenticated Ethernet driver's ndo_setup_tc. Only TC_SETUP_FT
 * is admitted, never TC_SETUP_BLOCK. Native FT dispatch supplies both directions
 * to the registered block callback; unsupported devices retain software paths.
 */
int mtk_ppe_native_ft_setup(struct mtk_ppe_native_ft *ft,
                           struct net_device *dev, enum tc_setup_type type,
                           void *type_data);
/* Drain callbacks and invalidate hardware before link/MTU/identity/session or
 * transport/clock ownership changes. Existing bindings stay revoked: native
 * unbind/rebind is required before fresh hardware grants. This is not policy.
 */
int mtk_ppe_native_ft_revoke(struct mtk_ppe_native_ft *ft);
/* Baseline CPU delivery is independent of a block binding or flow grant. */
int mtk_ppe_native_ft_prepare_software(struct mtk_ppe_native_ft *ft);
/* The frontend gate protects the engine lifetime during cached observation. */
int mtk_ppe_native_ft_status(struct mtk_ppe_native_ft *ft,
                             const struct net_device *dev,
                             struct mtk_ppe_native_flow_status *status);
/* Final two-phase teardown. Stop without RTNL or any lock needed by workers;
 * it blocks callbacks and frees/quarantines the engine. Keep the owner reference
 * until host setup entrypoints are withdrawn, then put exactly once. Surviving
 * native block callbacks retain a safe closed frontend until native release.
 */
int mtk_ppe_native_ft_stop(struct mtk_ppe_native_ft *ft);
void mtk_ppe_native_ft_put(struct mtk_ppe_native_ft *ft);
#endif
