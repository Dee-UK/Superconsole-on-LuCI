/* SPDX-License-Identifier: GPL-2.0-only */
#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_MED)
#include <linux/mtk_ppe_med.h>

int mtk_ppe_ccmni_endpoint(const struct net_device *dev,
                           struct mtk_ppe_mdma_endpoint *result)
{
 struct ccmni_instance *ccmni;
 struct ccmni_ctl_block *ctlb;
 struct ccmni_ccci_ops *ops;
 struct eth_pdu_info_t eth_pdu;
 struct mtk_ppe_mdma_endpoint endpoint = {};
 int index, count;
 if (!result)
  return -EINVAL;
 memset(result, 0, sizeof(*result));
 if (!dev || dev->netdev_ops != &ccmni_netdev_ops || !mtk_ppe_med_ready())
  return -ENODEV;
 ccmni = netdev_priv(dev);
 if (READ_ONCE(ccmni->dev) != dev || READ_ONCE(ccmni->md_id) != 0)
  return -ENODEV;
 ctlb = READ_ONCE(ccmni->ctlb);
 if (!ctlb || READ_ONCE(ccmni_ctl_blk[0]) != ctlb)
  return -ENODEV;
 ops = READ_ONCE(ctlb->ccci_ops);
 if (!ops)
  return -ENODEV;
 index = READ_ONCE(ccmni->index);
 count = READ_ONCE(ops->ccmni_num);
 if (index < 0 || count < 1 || (unsigned int)count > ARRAY_SIZE(ctlb->ccmni_inst) ||
     index >= count || READ_ONCE(ctlb->ccmni_inst[index]) != ccmni)
  return -ENODEV;
 eth_pdu = get_eth_pdu_info();
 if (eth_pdu.eth_mode && eth_pdu.eth_id == index)
  return -EOPNOTSUPP;
 endpoint = (struct mtk_ppe_mdma_endpoint) {
  .ntype = MTK_PPE_MDMA_MODEM_TYPE, .channel = index,
  .channel_count = count, .rx_ppe = MTK_PPE_MDMA_RX_PPE,
 };
 *result = endpoint;
 return 0;
}
EXPORT_SYMBOL_GPL(mtk_ppe_ccmni_endpoint);
#endif
