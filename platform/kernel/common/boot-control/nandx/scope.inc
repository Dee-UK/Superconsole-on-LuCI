/* SPDX-License-Identifier: GPL-2.0-only */
/* Included by core_io.c. Its caller holds the existing NAND mutex and power. */
#include "lk-ab0-scope.h"
#ifdef __KERNEL__
#include <linux/sched.h>
#endif

static struct {
	const void *owner;
	u64 base;
	struct sc_ab0_geometry geometry;
	sc_ab0_byte target[SC_AB0_RECORD_BYTES];
	unsigned int bank;
	enum nandx_ab0_operation operation;
} nandx_ab0_scope;

bool nandx_ab0_session(void)
{
	return nandx_ab0_scope.owner == current;
}

int nandx_ab0_begin(u64 base, const struct sc_ab0_geometry *g,
		   const sc_ab0_byte target[SC_AB0_RECORD_BYTES])
{
	u64 bytes;
	if (nandx_ab0_scope.owner)
		return -EBUSY;
	if (!g || !target || !sc_lk_ab0_geometry_valid(g, g->copies * g->erase_bytes) ||
	    g->erase_bytes != 262144 || g->page_bytes != 4096 || base % g->erase_bytes)
		return -EINVAL;
	bytes = (u64)g->copies * g->erase_bytes;
	if (!g_nandx || g_nandx->info.total_size < bytes ||
	    base > g_nandx->info.total_size - bytes ||
	    (base + bytes) / 4096 > 0x100000000ULL)
		return -EINVAL;
	nandx_ab0_scope.base = base;
	nandx_ab0_scope.geometry = *g;
	memcpy(nandx_ab0_scope.target, target, SC_AB0_RECORD_BYTES);
	nandx_ab0_scope.operation = NANDX_AB0_NONE;
	nandx_ab0_scope.owner = current;
	return 0;
}

int nandx_ab0_arm(unsigned int bank, enum nandx_ab0_operation operation)
{
	if (!nandx_ab0_session())
		return -EPERM;
	if (nandx_ab0_scope.operation != NANDX_AB0_NONE)
		return -EBUSY;
	if (bank >= nandx_ab0_scope.geometry.copies ||
	    (operation != NANDX_AB0_ERASE && operation != NANDX_AB0_PROGRAM))
		return -EINVAL;
	nandx_ab0_scope.bank = bank;
	nandx_ab0_scope.operation = operation;
	return 0;
}

void nandx_ab0_idle(void)
{
	if (nandx_ab0_session())
		nandx_ab0_scope.operation = NANDX_AB0_NONE;
}

int nandx_ab0_end(void)
{
	if (!nandx_ab0_scope.owner)
		return 0;
	if (!nandx_ab0_session())
		return -EPERM;
	memset(&nandx_ab0_scope, 0, sizeof(nandx_ab0_scope));
	return 0;
}

bool nandx_ab0_allows(u64 offset, size_t bytes, bool erase,
		    const u8 *data, const u8 *oob)
{
	const struct sc_ab0_geometry *g = &nandx_ab0_scope.geometry;
	size_t i;
	if (!nandx_ab0_session() ||
	    nandx_ab0_scope.operation != (erase ? NANDX_AB0_ERASE : NANDX_AB0_PROGRAM) ||
	    offset != nandx_ab0_scope.base + (u64)nandx_ab0_scope.bank * g->erase_bytes ||
	    bytes != (erase ? g->erase_bytes : g->page_bytes))
		return false;
	if (erase)
		return !data && !oob;
	if (!data)
		return false;
	for (i = 0; i < bytes; i++) {
		u8 expected = i >= g->record_offset && i - g->record_offset < SC_AB0_RECORD_BYTES ?
			nandx_ab0_scope.target[i - g->record_offset] : 0xff;
		if (data[i] != expected)
			return false;
	}
	return !oob || !memchr_inv(oob, 0xff, 64);
}
