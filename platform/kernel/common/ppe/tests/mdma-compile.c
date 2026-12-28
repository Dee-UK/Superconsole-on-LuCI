// SPDX-License-Identifier: GPL-2.0-only
/* Compile-only API boundary: never linked into a product or loaded on a device. */
#include "mtk_ppe_mdma.h"

int sc_ppe_mdma_compile_probe(const void *snapshot, size_t size,
			     struct mtk_ppe_mdma_hint *hint);

int sc_ppe_mdma_compile_probe(const void *snapshot, size_t size,
			     struct mtk_ppe_mdma_hint *hint)
{
	return mtk_ppe_mdma_decode(snapshot, size, MTK_PPE_MDMA_ENTRIES, hint);
}
