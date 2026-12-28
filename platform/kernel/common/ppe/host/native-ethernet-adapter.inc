/* SPDX-License-Identifier: GPL-2.0-only */
/* Included inside the existing native Ethernet driver. The small SC_NATIVE_*
 * selectors identify a SoC/driver layout; every ownership/lifecycle operation
 * below is shared. No router model, interface name or per-unit address is used.
 */
#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_ETH)
#include <linux/mtk_ppe_native_eth.h>
#include <linux/ethtool.h>
#include <linux/of.h>
#include <net/dsa.h>
#if SC_NATIVE_HAS_OLD_TC
#include "mtk_ppe.h"
#endif

static const struct net_device_ops mtk_netdev_ops;
/* GDMA distinguishes own-MAC traffic (15:12) from other unicast (3:0).
 * A routed bridge can have a different address from its physical MAC. Route
 * both unicast classes, leaving broadcast (11:8) and multicast (7:4) alone. */
#define SC_NATIVE_UNICAST_MASK (GENMASK(15, 12) | GENMASK(3, 0))
#define SC_NATIVE_UNICAST_PPE0 ((3U << 12) | 3U)

static const char sc_native_stat_names[MTK_NATIVE_STAT_COUNT][ETH_GSTRING_LEN] = {
 [MTK_NATIVE_PRESENT] = "native_ppe_present",
 [MTK_NATIVE_READY] = "native_ppe_ready",
 [MTK_NATIVE_ENABLED] = "native_ppe_enabled",
 [MTK_NATIVE_DMA_SAFE] = "native_ppe_dma_safe",
 [MTK_NATIVE_DEAD] = "native_ppe_dead",
 [MTK_NATIVE_QUARANTINED] = "native_ppe_quarantined",
 [MTK_NATIVE_ACTIVE_UP] = "native_ppe_active_up",
 [MTK_NATIVE_ACTIVE_DOWN] = "native_ppe_active_down",
 [MTK_NATIVE_SLOTS_UP] = "native_ppe_slots_up",
 [MTK_NATIVE_SLOTS_DOWN] = "native_ppe_slots_down",
 [MTK_NATIVE_TABLE_ENTRIES] = "native_ppe_table_entries",
 [MTK_NATIVE_FLOW_LIMIT] = "native_ppe_flow_limit",
 [MTK_NATIVE_ACCEPTED] = "native_ppe_engine_accepted",
 [MTK_NATIVE_REFUSED] = "native_ppe_engine_refused",
 [MTK_NATIVE_BYTES_UP] = "native_ppe_bytes_up",
 [MTK_NATIVE_BYTES_DOWN] = "native_ppe_bytes_down",
 [MTK_NATIVE_PACKETS_UP] = "native_ppe_packets_up",
 [MTK_NATIVE_PACKETS_DOWN] = "native_ppe_packets_down",
 [MTK_NATIVE_LAST_POLL_UP] = "native_ppe_last_poll_up_jiffies",
 [MTK_NATIVE_LAST_POLL_DOWN] = "native_ppe_last_poll_dn_jiffies",
 [MTK_NATIVE_HW_FAULTS] = "native_ppe_hw_faults",
 [MTK_NATIVE_REVOKES] = "native_ppe_revokes",
 [MTK_NATIVE_MED_READY] = "native_ppe_med_ready",
 [MTK_NATIVE_MED_GENERATION] = "native_ppe_med_generation",
 [MTK_NATIVE_MED_CONSUMED] = "native_ppe_med_consumed",
 [MTK_NATIVE_MED_DROPPED] = "native_ppe_med_dropped",
 [MTK_NATIVE_MED_UNAVAILABLE] = "native_ppe_med_unavailable",
 [MTK_NATIVE_MED_BAD_INDEX] = "native_ppe_med_bad_index",
 [MTK_NATIVE_MED_TIMEOUTS] = "native_ppe_med_timeouts",
 [MTK_NATIVE_MED_FAULTED] = "native_ppe_med_faulted",
 [MTK_NATIVE_REFUSED_RULE] = "native_ppe_refused_rule",
 [MTK_NATIVE_REFUSED_UNAVAILABLE] = "native_ppe_refused_unavailable",
 [MTK_NATIVE_REFUSED_TOPOLOGY] = "native_ppe_refused_topology",
 [MTK_NATIVE_REFUSED_ENDPOINT] = "native_ppe_refused_endpoint",
 [MTK_NATIVE_REFUSED_DUPLICATE] = "native_ppe_refused_duplicate",
 [MTK_NATIVE_REFUSED_FULL] = "native_ppe_refused_full",
 [MTK_NATIVE_REFUSED_TABLE] = "native_ppe_refused_table",
 [MTK_NATIVE_RETIRED] = "native_ppe_retired",
};

static void sc_native_eth_stat_strings(u8 *data)
{
 memcpy(data, sc_native_stat_names, sizeof(sc_native_stat_names));
}

/* Native DSA forwards TC_SETUP_FT through its actual CPU conduit. Flow rules
 * still name the user interface. Preserve that identity for notifier/lifetime
 * ownership, and resolve only the hardware route to its authenticated MAC.
 */
static const struct net_device *sc_native_conduit(const struct net_device *dev)
{
#if IS_REACHABLE(CONFIG_NET_DSA)
 if (dev && dsa_user_dev_check(dev))
  return dsa_port_to_conduit(dsa_port_from_netdev((struct net_device *)dev));
#endif
 return dev;
}

static int sc_native_ethernet_tag(void *ctx, const struct net_device *dev)
{
 const struct net_device *conduit = sc_native_conduit(dev);
 (void)ctx;
#if IS_REACHABLE(CONFIG_NET_DSA)
 if (dev && dsa_user_dev_check(dev)) {
  struct dsa_port *dp = dsa_port_from_netdev((struct net_device *)dev), *other;
  unsigned int users = 0;
  /* The v1 tuple key has no switch-user discriminator. Admit only one
   * configured user behind one directly attached MTK-tag switch. No LAG,
   * cascades or VLAN stacking; unsupported paths retain software routing. */
  if (!dp->cpu_dp || dp->ds != dp->cpu_dp->ds || dp->lag ||
      dp->cpu_dp->tag_ops->proto != DSA_TAG_PROTO_MTK || dp->index >= 8 || !(conduit->features & NETIF_F_HW_TC))
   return -EOPNOTSUPP;
  dsa_switch_for_each_user_port(other, dp->ds)
   if (dsa_port_to_conduit(other) == conduit)
    users++;
  if (users != 1)
   return -EOPNOTSUPP;
  return 1U << dp->index;
 }
#endif
 /* A conduit is legal for FT binding, never an untagged flow endpoint. */
 return conduit && netdev_uses_dsa(conduit) ? -EOPNOTSUPP : 0;
}

static int sc_native_ethernet_port(void *ctx, const struct net_device *dev)
{
 struct mtk_eth *eth = ctx;
 struct mtk_mac *mac;
 dev = sc_native_conduit(dev);
 if (!dev || dev->netdev_ops != &mtk_netdev_ops)
  return 0;
 mac = netdev_priv(dev);
 if (mac->hw != eth || mac->id < 0 || mac->id >= 2 ||
     eth->netdev[mac->id] != dev || eth->mac[mac->id] != mac)
  return 0;
 return mac->id + 1;
}

static bool sc_native_ethernet_ready(void *ctx)
{
 struct mtk_eth *eth = ctx;
 return test_bit(MTK_HW_INIT, &eth->state) && refcount_read(&eth->dma_refcnt) &&
        SC_NATIVE_DMA_DOMAIN_VALID(eth);
}

static int sc_native_gdma_register(int port, u32 *reg)
{
 u32 first = MTK_GDMA_FWD_CFG(0), last = MTK_GDMA_FWD_CFG(1);
 /* The retained BSP macro does not parenthesize its argument. Keep the
  * one-based port conversion grouped, and reject an invalid register before
  * taking page_lock or issuing any MMIO. */
 *reg = MTK_GDMA_FWD_CFG((port - 1));
 if ((*reg & 3) || *reg < first || *reg > last)
  return -EINVAL;
 return 0;
}

static int sc_native_ethernet_validate_route(void *ctx, const struct net_device *dev)
{
 struct mtk_eth *eth = ctx;
 unsigned long flags;
 int port = sc_native_ethernet_port(eth, dev), ret;
 u32 reg, value;
 if (!port || !sc_native_ethernet_ready(eth))
  return -ENODEV;
 ret = sc_native_gdma_register(port, &reg);
 if (ret)
  return ret;
 spin_lock_irqsave(&eth->page_lock, flags);
 value = mtk_r32(eth, reg);
 ret = (value & SC_NATIVE_UNICAST_MASK) ==
       (MTK_GDMA_TO_PDMA & SC_NATIVE_UNICAST_MASK) ? 0 : -EBUSY;
 spin_unlock_irqrestore(&eth->page_lock, flags);
 return ret;
}

static int sc_native_ethernet_route(void *ctx, const struct net_device *dev,
                                    bool enable, struct mtk_ppe_eth_route_state *state)
{
 struct mtk_eth *eth = ctx;
 unsigned long flags;
 int port, ret = 0;
 u32 reg, value, current_route;
 if (!state)
  return -EINVAL;
 if (!enable && !state->active)
  return 0;
 port = sc_native_ethernet_port(eth, dev);
 if (!port)
  return -EINVAL;
 if (enable && !sc_native_ethernet_ready(eth))
  return -ENODEV;
 ret = sc_native_gdma_register(port, &reg);
 if (ret)
  return ret;
 spin_lock_irqsave(&eth->page_lock, flags);
 value = mtk_r32(eth, reg);
 current_route = value & SC_NATIVE_UNICAST_MASK;
 if (enable) {
  if (state->active) {
   ret = current_route == SC_NATIVE_UNICAST_PPE0 ? 0 : -EIO;
   goto out;
  }
  /* A selected native trial must begin with the driver's software route.
   * Do not steal an existing PPE/drop/other controller's selector. */
  if (current_route != (MTK_GDMA_TO_PDMA & SC_NATIVE_UNICAST_MASK)) {
   ret = -EBUSY;
   goto out;
  }
  state->saved_unicast = current_route;
  state->active = true;
  mtk_w32(eth, (value & ~SC_NATIVE_UNICAST_MASK) | SC_NATIVE_UNICAST_PPE0, reg);
  if ((mtk_r32(eth, reg) & SC_NATIVE_UNICAST_MASK) != SC_NATIVE_UNICAST_PPE0)
   ret = -EIO;
 } else if (state->active) {
  if (current_route != SC_NATIVE_UNICAST_PPE0 && current_route != state->saved_unicast) {
   ret = -EBUSY;
   goto out;
  }
  mtk_w32(eth, (value & ~SC_NATIVE_UNICAST_MASK) | state->saved_unicast, reg);
  if ((mtk_r32(eth, reg) & SC_NATIVE_UNICAST_MASK) != state->saved_unicast)
   ret = -EIO;
  else
   state->active = false;
 }
out:
 spin_unlock_irqrestore(&eth->page_lock, flags);
 return ret;
}

static const struct mtk_ppe_native_eth_ops sc_native_eth_ops = {
 .ethernet_port = sc_native_ethernet_port,
 .host_ready = sc_native_ethernet_ready,
 .validate_route = sc_native_ethernet_validate_route,
 .route = sc_native_ethernet_route,
 .ethernet_tag = sc_native_ethernet_tag,
};

static void sc_native_eth_revoke(struct mtk_eth *eth)
{
 int ret = mtk_ppe_native_eth_revoke(eth->native_ppe);
 if (ret && ret != -ENODEV)
  dev_warn_ratelimited(eth->dev, "native PPE revoke failed: %d; reservation retained\n", ret);
}

static void sc_native_eth_pause(struct mtk_eth *eth)
{
 int ret = mtk_ppe_native_eth_pause(eth->native_ppe);
 if (ret && ret != -ENODEV)
  dev_warn_ratelimited(eth->dev, "native PPE pause failed: %d; reservation retained\n", ret);
}

static void sc_native_eth_resume(struct mtk_eth *eth)
{
 int ret = mtk_ppe_native_eth_resume(eth->native_ppe);
 if (ret && ret != -ENODEV)
  dev_warn_ratelimited(eth->dev, "native PPE software transport unavailable: %d\n", ret);
}

static void sc_native_eth_attach(struct mtk_eth *eth, struct resource *resource)
{
 struct mtk_ppe_native_eth_spec spec = {
  .dev = eth->dev, .fe = eth->base, .ethsys = eth->ethsys,
  .soc = SC_NATIVE_SOC_ID, .ops = &sc_native_eth_ops, .ctx = eth,
  .software_transport = IS_ENABLED(CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX),
 };
 int ret;
 if (!of_device_is_compatible(eth->dev->of_node, SC_NATIVE_SOC_COMPAT))
  return;
 if (!resource || !SC_NATIVE_HOST_ADMISSIBLE(eth)) {
  dev_warn(eth->dev, "native PPE unavailable: unsupported host/DMA ownership\n");
  return;
 }
 spec.fe_bytes = resource_size(resource);
 ret = mtk_ppe_native_eth_create(&spec, &eth->native_ppe);
 if (ret)
  dev_warn(eth->dev, "native PPE unavailable: %d; software forwarding retained\n", ret);
}

static void sc_native_eth_features(struct mtk_eth *eth, struct net_device *dev)
{
 if (of_device_is_compatible(eth->dev->of_node, SC_NATIVE_SOC_COMPAT)) {
  /* Called before register_netdev; standard ethtool admission stays effective. */
  dev->hw_features |= NETIF_F_HW_TC;
  dev->features |= NETIF_F_HW_TC;
 }
}

static void sc_native_eth_shutdown(struct mtk_eth *eth)
{
 int ret = mtk_ppe_native_eth_stop(eth->native_ppe);
 if (ret)
  dev_warn(eth->dev, "native PPE shutdown failed: %d; DMA reservation retained\n", ret);
}

static void sc_native_eth_detach(struct mtk_eth *eth)
{
 mtk_ppe_native_eth_put(eth->native_ppe);
 eth->native_ppe = NULL;
}

static int sc_native_eth_setup_tc(struct net_device *dev, enum tc_setup_type type,
                                  void *type_data)
{
 struct mtk_mac *mac = netdev_priv(dev);
 struct mtk_eth *eth = mac->hw;
 if (of_device_is_compatible(eth->dev->of_node, SC_NATIVE_SOC_COMPAT))
  return mtk_ppe_native_eth_setup(eth->native_ppe, dev, type, type_data);
#if SC_NATIVE_HAS_OLD_TC
 return mtk_eth_setup_tc(dev, type, type_data);
#else
 return -EOPNOTSUPP;
#endif
}
#endif
