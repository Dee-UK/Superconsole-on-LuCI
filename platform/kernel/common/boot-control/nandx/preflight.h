/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_LK_AB0_NANDX_PREFLIGHT_H
#define SC_LK_AB0_NANDX_PREFLIGHT_H
#include <linux/types.h>
/* Internal built-in NANDX interface. Caller holds runtime power and the NAND
 * device mutex, supplies disjoint bank/scratch buffers and checks actual BBT.
 * Output is usable only on zero return. This grants no write scope and exposes
 * no userspace interface. The later backend must validate the selected PMT extent
 * and pass the complete snapshot to the existing record planner/transaction.
 */
int nandx_lk_ab0_read_bank(u64 offset, u8 *bank, size_t bank_bytes,
			 u8 *scratch, size_t scratch_bytes);
#endif
