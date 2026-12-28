/* SPDX-License-Identifier: GPL-2.0-only */
/* Included by the native driver, after its checked power/lock helpers. */
#include "lk-ab0-scope.h"
#include "lk-ab0-nandx.h"
#include "native-nvmem.h"

struct nandx_ab0_backend {
	struct mtd_info *master;
	u64 base;
	struct sc_ab0_geometry geometry;
	u8 *scratch;
	bool held;
};

static int nandx_ab0_lock(void *context)
{
	struct nandx_ab0_backend *b = context;
	int ret;
	if (b->held)
		return -EBUSY;
	ret = nandx_get_device(b->master);
	if (ret)
		return ret;
	b->held = true;
	return 0;
}

static void nandx_ab0_unlock(void *context)
{
	struct nandx_ab0_backend *b = context;
	if (b->held) {
		b->held = false;
		nandx_release_device(b->master);
	}
}

static int nandx_ab0_bank(struct nandx_ab0_backend *b, unsigned int bank, u64 *offset)
{
	if (!b->held || bank >= b->geometry.copies)
		return -EPERM;
	*offset = b->base + (u64)bank * b->geometry.erase_bytes;
	return 0;
}

static int nandx_ab0_good(void *context, unsigned int bank)
{
	struct nandx_ab0_backend *b = context;
	struct nandx_nfc *nfc = b->master->priv;
	u64 offset;
	int ret = nandx_ab0_bank(b, bank, &offset);
	if (ret)
		return ret;
	ret = bbt_is_bad(&nfc->info, offset);
	return ret ? (ret < 0 ? ret : -EIO) : 0;
}

static int nandx_ab0_read(void *context, unsigned int bank, sc_ab0_byte *out, size_t bytes)
{
	struct nandx_ab0_backend *b = context;
	u64 offset;
	int ret = nandx_ab0_bank(b, bank, &offset);
	if (ret)
		return ret;
	return nandx_lk_ab0_read_bank(offset, out, bytes, b->scratch, 4352);
}

static int nandx_ab0_open(void *context, const struct sc_ab0_geometry *g,
			  const struct sc_ab0_plan *plan)
{
	struct nandx_ab0_backend *b = context;
	if (!b->held || !g || !plan || g->erase_bytes != b->geometry.erase_bytes ||
	    g->page_bytes != b->geometry.page_bytes || g->record_offset != b->geometry.record_offset ||
	    g->copies != b->geometry.copies || g->allowed_slots != b->geometry.allowed_slots)
		return -EPERM;
	return nandx_ab0_begin(b->base, g, plan->target);
}

static int nandx_ab0_erase(void *context, unsigned int bank)
{
	struct nandx_ab0_backend *b = context;
	u64 offset;
	int ret = nandx_ab0_bank(b, bank, &offset);
	if (ret)
		return ret;
	ret = nandx_ab0_arm(bank, NANDX_AB0_ERASE);
	if (ret)
		return ret;
	ret = nandx_erase(offset, b->geometry.erase_bytes);
	nandx_ab0_idle();
	return ret ? (ret < 0 ? ret : -EIO) : 0;
}

static int nandx_ab0_program(void *context, unsigned int bank,
			     const sc_ab0_byte *page, size_t bytes)
{
	struct nandx_ab0_backend *b = context;
	u64 offset;
	int ret = nandx_ab0_bank(b, bank, &offset);
	if (ret)
		return ret;
	if (!page || bytes != b->geometry.page_bytes)
		return -EINVAL;
	ret = nandx_ab0_arm(bank, NANDX_AB0_PROGRAM);
	if (ret)
		return ret;
	ret = nandx_write((u8 *)page, NULL, offset, bytes);
	nandx_ab0_idle();
	return ret ? (ret < 0 ? ret : -EIO) : 0;
}

static int nandx_ab0_close(void *context)
{
	struct nandx_ab0_backend *b = context;
	return b->held ? nandx_ab0_end() : -EPERM;
}

static const struct sc_ab0_backend nandx_ab0_operations = {
	.lock = nandx_ab0_lock, .unlock = nandx_ab0_unlock, .good = nandx_ab0_good,
	.read = nandx_ab0_read, .begin = nandx_ab0_open, .erase = nandx_ab0_erase,
	.program = nandx_ab0_program, .end = nandx_ab0_close,
};
