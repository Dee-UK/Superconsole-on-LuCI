/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_AB0_TRANSACTION_H
#define SC_AB0_TRANSACTION_H
#include "lk-ab0.h"

/* Internal synchronous backend contract, not a userspace write interface.
 * All int callbacks return exactly zero on full success, nonzero on failure.
 * lock failure must leave no lock held; after success unlock is unconditional.
 * begin/end are paired even when begin fails, so partial admission is revoked.
 * No callback may retain buffers or asynchronously access media after return.
 * A real backend must authorize the actual caller, derive the trusted boot slot,
 * serialize every competing access, validate ECC/OOB/geometry and confine each
 * operation to its selected bank and the admitted record. The optional native
 * NANDX implementation is separately selected and does not activate frozen DTs.
 */
struct sc_ab0_backend {
	int (*lock)(void *context);
	void (*unlock)(void *context);
	int (*good)(void *context, unsigned int bank);
	int (*read)(void *context, unsigned int bank, sc_ab0_byte *out, size_t length);
	int (*begin)(void *context, const struct sc_ab0_geometry *geometry,
		     const struct sc_ab0_plan *plan);
	int (*erase)(void *context, unsigned int bank);
	int (*program)(void *context, unsigned int bank, const sc_ab0_byte *page, size_t length);
	int (*end)(void *context);
};
enum sc_ab0_tx_result {
	SC_AB0_TX_OK, SC_AB0_TX_ARGUMENT, SC_AB0_TX_LOCK, SC_AB0_TX_BAD_BANK,
	SC_AB0_TX_READ, SC_AB0_TX_PLAN, SC_AB0_TX_BEGIN, SC_AB0_TX_CHANGED,
	SC_AB0_TX_ERASE, SC_AB0_TX_NOT_ERASED, SC_AB0_TX_PROGRAM,
	SC_AB0_TX_VERIFY, SC_AB0_TX_END, SC_AB0_TX_AUTHORIZATION
};
struct sc_ab0_tx_report {
	enum sc_ab0_tx_result result;
	enum sc_ab0_result planner_result;
	int backend_error, end_error;
	unsigned int failed_bank, attempted_mask, completed_mask;
};
/* Buffers, geometry, backend and report must be mutually disjoint, stable
 * objects for the call. snapshot holds every full bank, scratch one full bank,
 * page one full page. The engine allocates no memory, retries nothing, never
 * marks a block bad, and changes only the preferred booted slot's retry byte.
 * attempted does not imply completed; failures may leave that bank indeterminate.
 */
enum sc_ab0_tx_result sc_lk_ab0_acknowledge(const struct sc_ab0_backend *backend,
		void *context, const struct sc_ab0_geometry *geometry, int booted_slot,
		sc_ab0_byte *snapshot, size_t snapshot_bytes,
		sc_ab0_byte *scratch, size_t scratch_bytes,
		sc_ab0_byte *page, size_t page_bytes, struct sc_ab0_tx_report *report);
/* Opt-in slot selector. -1 queries the current preference, 0/1 request
 * a settled slot. selected returns the preference before the operation.
 * Only the two priority bytes may change. Uses the same locked transaction.
 */
enum sc_ab0_tx_result sc_lk_ab0_select(int request, int *selected,
		const struct sc_ab0_backend *b,
		void *context, const struct sc_ab0_geometry *g, int slot,
		sc_ab0_byte *snapshot, size_t snapshot_bytes,
		sc_ab0_byte *scratch, size_t scratch_bytes,
		sc_ab0_byte *page, size_t page_bytes, struct sc_ab0_tx_report *r);
#endif
