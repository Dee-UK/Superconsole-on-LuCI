/* SPDX-License-Identifier: GPL-2.0-only */
/* MediaTek NANDX driver, Copyright (C) 2020 MediaTek Inc.
 * SuperConsole changes: checked runtime PM and error propagation.
 * Exact enclosing source is identified by source.lock.json.
 */
static int nandx_get_device(struct mtd_info *mtd)
{
	struct nandx_nfc *nfc = (struct nandx_nfc *)mtd->priv;
	int ret;

	ret = pm_runtime_resume_and_get(mtd->dev.parent);
	if (ret < 0)
		return ret;
	mutex_lock(&nfc->lock);
	return 0;
}

static int nandx_get_oob_device(struct mtd_info *mtd, bool write)
{
	u8 **buffer = write ? &nandx_write_buffer : &nandx_read_buffer;
	int ret = nandx_get_device(mtd);

	if (ret)
		return ret;
	/* Shared buffers are allocated only while the device mutex is held. */
	if (!*buffer)
		*buffer = kmalloc(2 * mtd->writesize, GFP_NOIO);
	if (!*buffer) {
		nandx_release_device(mtd);
		return -ENOMEM;
	}
	return 0;
}

static int nand_read(struct mtd_info *mtd, loff_t from, size_t len,
					 size_t *retlen, uint8_t *buf)
{
	int ret;

	*retlen = 0;
	ret = nandx_get_device(mtd);
	if (ret)
		return ret;
	ret = nand_operation(mtd, from, len, retlen, buf, NULL, true);
	if (ret >= (int)mtd->bitflip_threshold)
		pr_err("read from: 0x%llx, len: %ld, bitflips: %d exceed threshold %d\n",
			from, len, ret, mtd->bitflip_threshold);

	nandx_release_device(mtd);
	return ret;
}

static int nand_write(struct mtd_info *mtd, loff_t to, size_t len,
					  size_t *retlen, const uint8_t *buf)
{
	int ret;

	*retlen = 0;
	ret = nandx_get_device(mtd);
	if (ret)
		return ret;
	ret = nand_operation(mtd, to, len, retlen, (uint8_t *)buf,
						 NULL, false);
	nandx_release_device(mtd);
	return ret;
}

void nand_sync(struct mtd_info *mtd)
{
	int ret = nandx_get_device(mtd);

	if (ret) {
		dev_err(mtd->dev.parent, "NAND sync power resume failed: %d\n", ret);
		return;
	}
	ret = nandx_sync();
	if (ret)
		dev_err(mtd->dev.parent, "NAND synchronization failed: %d\n", ret);
	nandx_release_device(mtd);
}
