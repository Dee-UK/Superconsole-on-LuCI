#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)
static const struct net_device_ops ccmni_netdev_ops;

static int ccmni_native_fill_forward_path(struct net_device_path_ctx *ctx,
					 struct net_device_path *path)
{
	const struct net_device *dev = ctx ? ctx->dev : NULL;
	struct ccmni_ccci_ops *ops;
	struct ccmni_ctl_block *ctlb;
	struct ccmni_instance *ccmni;
	struct mtk_ppe_mdma_endpoint endpoint;

	if (!path)
		return -EINVAL;
	memset(path, 0, sizeof(*path));
	if (!dev || dev->netdev_ops != &ccmni_netdev_ops)
		return -EOPNOTSUPP;
	ccmni = netdev_priv(dev);
	if (READ_ONCE(ccmni->dev) != dev || READ_ONCE(ccmni->md_id) != 0)
		return -ENODEV;
	ctlb = READ_ONCE(ccmni->ctlb);
	if (!ctlb)
		return -ENODEV;
	ops = READ_ONCE(ctlb->ccci_ops);
	if (!ops)
		return -ENODEV;

	endpoint = (struct mtk_ppe_mdma_endpoint) {
		.ntype = MTK_PPE_MDMA_MODEM_TYPE,
		.channel = READ_ONCE(ccmni->index),
		.channel_count = READ_ONCE(ops->ccmni_num),
		.rx_ppe = MTK_PPE_MDMA_RX_PPE,
	};
	return mtk_ppe_mdma_path_fill(ctx, path, &endpoint);
}
#endif
