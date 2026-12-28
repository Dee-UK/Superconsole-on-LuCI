// SPDX-License-Identifier: GPL-2.0-only
/* Native API/compiler probe only, never a provider or module admission. */
#include <linux/build_bug.h>
#include <linux/compiler.h>
#include <linux/mtk_ppe_mdma_tx.h>
#include <linux/stddef.h>

static_assert(sizeof(struct mtk_ppe_mdma_tx_words) == 8);
static_assert(offsetof(struct mtk_ppe_mdma_tx_words, minfo) == 4);
static_assert(offsetof(struct mtk_ppe_mdma_tx_words, winfo) == 6);
static_assert(MTK_PPE_MDMA_TX_CONTRACT_VERSION == 1);

int sc_ppe_mdma_tx_probe(int format, u32 seed, int type, int channel, int ring,
			struct mtk_ppe_mdma_tx_words *words);
int sc_ppe_mdma_tx_probe(int format, u32 seed, int type, int channel, int ring,
			struct mtk_ppe_mdma_tx_words *words)
{
	return mtk_ppe_mdma_tx_encode(format, seed, type, channel, ring, words);
}

const u32 sc_ppe_mdma_tx_abi[] __used = {
	MTK_PPE_MDMA_TX_CONTRACT_VERSION,
	sizeof(struct mtk_ppe_mdma_tx_words),
	offsetof(struct mtk_ppe_mdma_tx_words, minfo),
	offsetof(struct mtk_ppe_mdma_tx_words, winfo),
	MTK_PPE_MDMA_CHANNELS_MAX,
	MTK_PPE_MDMA_TX_V1_EXTENDED,
	MTK_PPE_MDMA_TX_V2,
};
