/* SPDX-License-Identifier: GPL-2.0-only */
#include "transaction.h"
#ifdef __KERNEL__
#include <linux/string.h>
#else
#include <string.h>
#endif

static int all_ff(const sc_ab0_byte *bytes, size_t length)
{
	while (length--)
		if (*bytes++ != 0xff)
			return 0;
	return 1;
}
static int expected_bank(const sc_ab0_byte *bank, const sc_ab0_byte *page,
			 const struct sc_ab0_geometry *g)
{
	return !memcmp(bank, page, g->page_bytes) &&
		all_ff(bank + g->page_bytes, g->erase_bytes - g->page_bytes);
}

/* Selection is stricter than acknowledgement. Require four identical,
 * healthy, settled records and zero update flags. A partial transaction
 * must not switch the first (loader-preferred) copy ahead of its mirrors.
 */
static enum sc_ab0_result select_plan(const sc_ab0_byte *snapshot, size_t length,
		const struct sc_ab0_geometry *g, int request, int *selected,
		struct sc_ab0_plan *plan)
{
	static const sc_ab0_byte settled[2][8] = {
		{15, 0, 1, 0, 14, 0, 1, 0}, {14, 0, 1, 0, 15, 0, 1, 0}
	};
	const sc_ab0_byte *fields = snapshot + g->record_offset + 8;
	unsigned int i;
	struct sc_ab0_geometry inspect = *g;
	int preferred;
	enum sc_ab0_result result;

	if (g->copies != 4 || request < -1 || request > 1)
		return SC_AB0_BAD_ARGUMENT;
	if (!memcmp(fields, settled[0], 8))
		preferred = 0;
	else if (!memcmp(fields, settled[1], 8))
		preferred = 1;
	else
		return SC_AB0_BAD_FORMAT;
	/* The acknowledgement mask restricts the RUNNING slot. Both priority
	 * orders must be readable for readback and cancellation. */
	inspect.allowed_slots = 3;
	result = sc_lk_ab0_plan(snapshot, length, &inspect, preferred, 15, plan);
	if (result != SC_AB0_OK)
		return result;
	if (plan->write_count || plan->valid_mask != 15)
		return SC_AB0_CONFLICT;
	*selected = preferred;
	if (request < 0 || request == preferred)
		return SC_AB0_OK;
	memcpy(plan->target + 8, settled[request], 8);
	for (i = g->copies; i; i--)
		plan->order[plan->write_count++] = i - 1;
	return SC_AB0_OK;
}

static enum sc_ab0_tx_result transact(int request, int *selected,
		const struct sc_ab0_backend *b,
		void *context, const struct sc_ab0_geometry *g, int slot,
		sc_ab0_byte *snapshot, size_t snapshot_bytes,
		sc_ab0_byte *scratch, size_t scratch_bytes,
		sc_ab0_byte *page, size_t page_bytes, struct sc_ab0_tx_report *r)
{
	struct sc_ab0_plan plan;
	unsigned int bank, i, j;
	int error;
	if (!r)
		return SC_AB0_TX_ARGUMENT;
	memset(r, 0, sizeof(*r));
	r->result = SC_AB0_TX_ARGUMENT;
	r->failed_bank = SC_AB0_MAX_COPIES;
	if (!b || !b->lock || !b->unlock || !b->good || !b->read ||
	    !b->begin || !b->erase || !b->program || !b->end ||
	    !snapshot || !scratch || !page ||
	    !sc_lk_ab0_geometry_valid(g, snapshot_bytes) ||
	    scratch_bytes != g->erase_bytes || page_bytes != g->page_bytes)
		return r->result;
	r->result = SC_AB0_TX_LOCK;
	error = b->lock(context);
	if (error)
		goto failed_lock;
	/* Preflight under the same serialization held through cleanup. */
	for (bank = 0; bank < g->copies; bank++) {
		r->failed_bank = bank;
		r->result = SC_AB0_TX_BAD_BANK;
		error = b->good(context, bank);
		if (error)
			goto unlock;
		r->result = SC_AB0_TX_READ;
		error = b->read(context, bank, snapshot + bank * g->erase_bytes, g->erase_bytes);
		if (error)
			goto unlock;
	}
	r->failed_bank = SC_AB0_MAX_COPIES;
	if (selected)
		r->planner_result = select_plan(snapshot, snapshot_bytes, g, request, selected, &plan);
	else
		r->planner_result = sc_lk_ab0_plan(snapshot, snapshot_bytes, g, slot,
						(1U << g->copies) - 1U, &plan);
	if (r->planner_result != SC_AB0_OK) {
		r->result = SC_AB0_TX_PLAN;
		goto unlock;
	}
	r->result = SC_AB0_TX_OK;
	if (!plan.write_count)
		goto unlock;
	memset(page, 0xff, g->page_bytes);
	memcpy(page + g->record_offset, plan.target, SC_AB0_RECORD_BYTES);
	r->result = SC_AB0_TX_BEGIN;
	error = b->begin(context, g, &plan);
	if (error)
		goto end;
	for (i = 0; i < plan.write_count; i++) {
		bank = plan.order[i];
		/* Revalidate all replicas, including the copies relied on for recovery,
		 * against the latest verified snapshot before each destructive step. */
		for (j = 0; j < g->copies; j++) {
			r->failed_bank = j;
			r->result = SC_AB0_TX_BAD_BANK;
			error = b->good(context, j);
			if (error)
				goto end;
			r->result = SC_AB0_TX_READ;
			error = b->read(context, j, scratch, g->erase_bytes);
			if (error)
				goto end;
			if (memcmp(scratch, snapshot + j * g->erase_bytes, g->erase_bytes)) {
				r->result = SC_AB0_TX_CHANGED;
				goto end;
			}
		}
		r->failed_bank = bank;
		r->attempted_mask |= 1U << bank;
		r->result = SC_AB0_TX_ERASE;
		error = b->erase(context, bank);
		if (error)
			goto end;
		r->result = SC_AB0_TX_READ;
		error = b->read(context, bank, scratch, g->erase_bytes);
		if (error)
			goto end;
		if (!all_ff(scratch, g->erase_bytes)) {
			r->result = SC_AB0_TX_NOT_ERASED;
			goto end;
		}
		r->result = SC_AB0_TX_PROGRAM;
		error = b->program(context, bank, page, g->page_bytes);
		if (error)
			goto end;
		r->result = SC_AB0_TX_READ;
		error = b->read(context, bank, scratch, g->erase_bytes);
		if (error)
			goto end;
		if (!expected_bank(scratch, page, g)) {
			r->result = SC_AB0_TX_VERIFY;
			goto end;
		}
		memcpy(snapshot + bank * g->erase_bytes, scratch, g->erase_bytes);
		r->completed_mask |= 1U << bank;
	}
	r->result = SC_AB0_TX_OK;
	r->failed_bank = SC_AB0_MAX_COPIES;
end:
	r->backend_error = error;
	r->end_error = b->end(context);
	if (r->end_error && r->result == SC_AB0_TX_OK)
		r->result = SC_AB0_TX_END;
unlock:
	b->unlock(context);
failed_lock:
	/* Keep both the primary media failure and any scope-revocation failure. */
	if (!r->backend_error)
		r->backend_error = error;
	return r->result;
}

enum sc_ab0_tx_result sc_lk_ab0_acknowledge(const struct sc_ab0_backend *b,
		void *context, const struct sc_ab0_geometry *g, int slot,
		sc_ab0_byte *snapshot, size_t snapshot_bytes,
		sc_ab0_byte *scratch, size_t scratch_bytes,
		sc_ab0_byte *page, size_t page_bytes, struct sc_ab0_tx_report *r)
{
	return transact(-1, NULL, b, context, g, slot, snapshot, snapshot_bytes, scratch,
			scratch_bytes, page, page_bytes, r);
}

enum sc_ab0_tx_result sc_lk_ab0_select(int request, int *selected,
		const struct sc_ab0_backend *b,
		void *context, const struct sc_ab0_geometry *g, int slot,
		sc_ab0_byte *snapshot, size_t snapshot_bytes,
		sc_ab0_byte *scratch, size_t scratch_bytes,
		sc_ab0_byte *page, size_t page_bytes, struct sc_ab0_tx_report *r)
{
	if (!selected || !g || slot < 0 || slot > 1 || !(g->allowed_slots & (1U << slot)))
		return SC_AB0_TX_ARGUMENT;
	return transact(request, selected, b, context, g, slot, snapshot, snapshot_bytes, scratch,
			scratch_bytes, page, page_bytes, r);
}
