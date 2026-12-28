/* SPDX-License-Identifier: GPL-2.0-only */
#include "control.h"
#ifdef __KERNEL__
#include <linux/string.h>
#else
#include <string.h>
#endif

int sc_lk_ab0_control_valid(const struct sc_ab0_control *c)
{
	const struct sc_ab0_backend *b;
	if (!c || !(b = c->backend) || !b->lock || !b->unlock || !b->good ||
	    !b->read || !b->begin || !b->erase || !b->program || !b->end ||
	    !c->snapshot || !c->scratch || !c->page ||
	    !sc_lk_ab0_geometry_valid(c->geometry, c->snapshot_bytes))
		return 0;
	return c->scratch_bytes == c->geometry->erase_bytes &&
		c->page_bytes == c->geometry->page_bytes && c->booted_slot >= 0 &&
		c->booted_slot <= 1 && (c->geometry->allowed_slots & (1U << c->booted_slot));
}

static enum sc_ab0_tx_result refuse(struct sc_ab0_tx_report *r, enum sc_ab0_tx_result result)
{
	if (r) {
		memset(r, 0, sizeof(*r));
		r->result = result;
		r->failed_bank = SC_AB0_MAX_COPIES;
	}
	return result;
}

enum sc_ab0_tx_result sc_lk_ab0_control_read(const struct sc_ab0_control *c,
		size_t offset, sc_ab0_byte *value, size_t bytes, struct sc_ab0_tx_report *r)
{
	struct sc_ab0_plan plan;
	const struct sc_ab0_backend *b;
	const struct sc_ab0_geometry *g;
	int error;
	refuse(r, SC_AB0_TX_ARGUMENT);
	if (!r || offset || !value || bytes != 1 || !sc_lk_ab0_control_valid(c))
		return SC_AB0_TX_ARGUMENT;
	b = c->backend;
	g = c->geometry;
	r->result = SC_AB0_TX_LOCK;
	error = b->lock(c->context);
	if (error)
		goto failed_lock;
	for (unsigned int bank = 0; bank < g->copies; bank++) {
		r->failed_bank = bank;
		r->result = SC_AB0_TX_BAD_BANK;
		error = b->good(c->context, bank);
		if (error)
			goto unlock;
		r->result = SC_AB0_TX_READ;
		error = b->read(c->context, bank, c->snapshot + bank * g->erase_bytes, g->erase_bytes);
		if (error)
			goto unlock;
	}
	r->failed_bank = SC_AB0_MAX_COPIES;
	r->planner_result = sc_lk_ab0_plan(c->snapshot, c->snapshot_bytes, g,
			c->booted_slot, (1U << g->copies) - 1U, &plan);
	if (r->planner_result != SC_AB0_OK) {
		r->result = SC_AB0_TX_PLAN;
		goto unlock;
	}
	*value = plan.write_count ? 1 : 0;
	r->result = SC_AB0_TX_OK;
unlock:
	b->unlock(c->context);
failed_lock:
	r->backend_error = error;
	return r->result;
}

enum sc_ab0_tx_result sc_lk_ab0_control_write(const struct sc_ab0_control *c,
		size_t offset, const sc_ab0_byte *value, size_t bytes, int authorised,
		struct sc_ab0_tx_report *r)
{
	if (authorised != 1)
		return refuse(r, SC_AB0_TX_AUTHORIZATION);
	if (!r || offset || !value || bytes != 1 || *value || !sc_lk_ab0_control_valid(c))
		return refuse(r, SC_AB0_TX_ARGUMENT);
	return sc_lk_ab0_acknowledge(c->backend, c->context, c->geometry, c->booted_slot,
			c->snapshot, c->snapshot_bytes, c->scratch, c->scratch_bytes,
			c->page, c->page_bytes, r);
}
