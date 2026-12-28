/* SPDX-License-Identifier: GPL-2.0-only */
/* Optional native child binding; included after backend.inc. */
#include <linux/of.h>
#include <linux/mtd/partitions.h>
static char nandx_ab0_group_id;

static void nandx_ab0_put_partition(void *partition)
{
	put_mtd_device(partition);
}

static int nandx_ab0_bind_node(struct platform_device *pdev, struct mtd_info *master,
			     struct device_node *node)
{
	struct device *dev = &pdev->dev;
	struct nandx_nfc *nfc = master->priv;
	struct nandx_ab0_backend *b;
	struct mtd_info *partition;
	const char *label;
	u64 base, length;
	u32 record, slots;
	int ret;

	if (of_property_read_string(node, "mediatek,partition-label", &label) ||
	    of_property_read_u64(node, "mediatek,partition-offset", &base) ||
	    of_property_read_u64(node, "mediatek,partition-size", &length) ||
	    of_property_read_u32(node, "mediatek,record-offset", &record) ||
	    of_property_read_u32(node, "mediatek,acknowledge-slots", &slots))
		return -EINVAL;
	if (master->type != MTD_NANDFLASH || master->writesize != 4096 ||
	    master->erasesize != 262144 || length < 2ULL * master->erasesize ||
	    length > SC_AB0_MAX_COPIES * (u64)master->erasesize ||
	    length % master->erasesize || base % master->erasesize ||
	    master->size < length || base > master->size - length)
		return -EINVAL;
	if (!devres_open_group(dev, &nandx_ab0_group_id, GFP_KERNEL))
		return -ENOMEM;
	b = devm_kzalloc(dev, sizeof(*b), GFP_KERNEL);
	if (!b) { ret = -ENOMEM; goto failed; }
	b->master = master;
	b->base = base;
	b->geometry = (struct sc_ab0_geometry) {
		.erase_bytes = master->erasesize, .page_bytes = master->writesize,
		.record_offset = record, .copies = length / master->erasesize,
		.allowed_slots = slots,
	};
	if (!sc_lk_ab0_geometry_valid(&b->geometry, length)) { ret = -EINVAL; goto failed; }
	partition = get_mtd_device_nm(label);
	if (IS_ERR(partition)) { ret = PTR_ERR(partition); goto failed; }
	ret = devm_add_action_or_reset(dev, nandx_ab0_put_partition, partition);
	if (ret) goto failed;
	if (mtd_get_master(partition) != master || partition == master ||
	    mtd_get_master_ofs(partition, 0) != base || partition->size != length ||
	    partition->writesize != master->writesize || partition->erasesize != master->erasesize ||
	    (master->flags & MTD_WRITEABLE) || (partition->flags & MTD_WRITEABLE)) {
		ret = -EROFS;
		goto failed;
	}
	b->scratch = devm_kmalloc(dev, 4352, GFP_KERNEL);
	if (!b->scratch) { ret = -ENOMEM; goto failed; }
	ret = sc_lk_ab0_nvmem_register(dev, &b->geometry, &nandx_ab0_operations, b, node);
	if (ret) goto failed;
	devres_close_group(dev, &nandx_ab0_group_id);
	nfc->ab0_resources = true;
	return 0;
failed:
	devres_release_group(dev, &nandx_ab0_group_id);
	return ret;
}

static int nandx_ab0_attach(struct platform_device *pdev, struct mtd_info *master)
{
	struct nandx_nfc *nfc = master->priv;
	struct device_node *child, *selected = NULL;
	int ret;
	nfc->ab0_resources = false;
	for_each_available_child_of_node(pdev->dev.of_node, child) {
		if (!of_device_is_compatible(child, "mediatek,lk-ab0-nandx"))
			continue;
		if (selected) {
			of_node_put(child);
			of_node_put(selected);
			return -EINVAL;
		}
		selected = of_node_get(child);
	}
	if (!selected)
		return 0;
	ret = nandx_ab0_bind_node(pdev, master, selected);
	of_node_put(selected);
	return ret;
}

static void nandx_ab0_detach(struct platform_device *pdev, struct mtd_info *master)
{
	struct nandx_nfc *nfc = master->priv;
	if (nfc->ab0_resources) {
		/* Unregister/wait for NVMEM callbacks, then release buffers and the
		 * partition reference, before MTD removal or controller/clock teardown. */
		devres_release_group(&pdev->dev, &nandx_ab0_group_id);
		nfc->ab0_resources = false;
	}
}
