/* SPDX-License-Identifier: GPL-2.0-only */
/* Internal NANDX reader; controller layout is owned by the existing driver. */
#include "lk-ab0-nandx.h"

int nandx_lk_ab0_read_bank(u64 offset, u8 *bank, size_t bank_bytes,
			 u8 *scratch, size_t scratch_bytes)
{
	struct nandx_desc *nandx = g_nandx;
	struct nand_chip *chip;
	struct nand_base *nand;
	struct nfi_base *nb;
	u8 oob[64];
	unsigned int page;
	int ret;

	if (!nandx || !nandx->chip)
		return -ENODEV;
	chip = nandx->chip;
	nand = chip->nand;
	if (!nand || !nand->nfi)
		return -ENODEV;
	nb = nfi_to_base(nand->nfi);
	/* Retain the existing safe engine's measured single-page BCH12 geometry. */
	if (!nandx->ecc_en || !nb->ecc_en || !nb->bad_mark_swap_en ||
	    nb->randomize_en || nandx->multi_en || nandx->min_write_pages != 1 ||
	    chip->page_size != 4096 || chip->block_size != 262144 ||
	    chip->block_pages != 64 || chip->sector_size != 512 ||
	    chip->sector_spare_size != 32 || nb->nfi.sector_spare_size != 32 ||
	    chip->oob_size != sizeof(oob) || nandx->info.ecc_strength != 12 ||
	    nandx->ops_len < 64)
		return -EOPNOTSUPP;
	if (!bank || !scratch || bank_bytes != 262144 || scratch_bytes < 4352 ||
	    offset % 262144 || nandx->info.total_size < 262144 ||
	    offset > nandx->info.total_size - 262144 || offset / 4096 > 0xffffffffULL - 63)
		return -EINVAL;
	/* Never let a read reset or implicitly flush another pending operation. */
	if (nandx->ops_current || nandx->mode != NANDX_IDLE)
		return -EBUSY;
	ret = nandx_read(bank, NULL, offset, bank_bytes);
	if (ret)
		return ret < 0 ? ret : -EUCLEAN;
	/* The record occupies page0. Preserve all exposed FDM bytes, not only
	 * MTD's smaller advertised free-OOB subset. Refuse corrections, metadata
	 * or a changing read; media/record disagreement must never authorize erase.
	 */
	memset(oob, 0xa5, sizeof(oob));
	ret = nandx_read(scratch, oob, offset, 4096);
	if (ret)
		return ret < 0 ? ret : -EUCLEAN;
	if (memcmp(scratch, bank, 4096))
		return -ESTALE;
	if (memchr_inv(oob, 0xff, sizeof(oob)))
		return -EUCLEAN;
	/* All other pages must be physically erased, including parity/spare bytes.
	 * An all-FF data read alone can be empty-page synthesis or a previously
	 * programmed FF payload. Reuse the existing raw verifier and restoration.
	 */
	for (page = memchr_inv(bank, 0xff, 4096) ? 1 : 0; page < 64; page++) {
		ret = e5_safe_erased_row(chip, offset / 4096 + page, scratch);
		if (ret)
			return ret < 0 ? ret : -EUCLEAN;
	}
	return 0;
}
