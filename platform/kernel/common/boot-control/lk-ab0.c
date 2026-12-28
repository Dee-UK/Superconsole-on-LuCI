/* SPDX-License-Identifier: GPL-2.0-only */
#include "lk-ab0.h"
#ifdef __KERNEL__
#include <linux/string.h>
#else
#include <string.h>
#endif

static const sc_ab0_byte sc_ab0_magic[8] = { 0, 0x41, 0x42, 0x30, 0xff, 0xff, 0xff, 0xff };
static int power_of_two(size_t n) { return n && !(n & (n - 1)); }
int sc_lk_ab0_geometry_valid(const struct sc_ab0_geometry *g, size_t length)
{
	return g && g->copies >= 2 && g->copies <= SC_AB0_MAX_COPIES &&
		power_of_two(g->erase_bytes) && g->erase_bytes <= 1024U * 1024U &&
		power_of_two(g->page_bytes) && g->page_bytes >= SC_AB0_RECORD_BYTES &&
		g->page_bytes <= g->erase_bytes &&
		g->record_offset <= g->page_bytes - SC_AB0_RECORD_BYTES &&
		length == g->copies * g->erase_bytes &&
		g->allowed_slots && !(g->allowed_slots & ~3U);
}
static int erased(const sc_ab0_byte *p, size_t n)
{
	while (n--)
		if (*p++ != 0xff)
			return 0;
	return 1;
}
int sc_lk_ab0_booted_slot(const char *line)
{
	int slot = -1;
	if (!line || strchr(line, '"') || strchr(line, '\''))
		return -1;
	while (*line) {
		size_t length;
		while (*line == ' ' || *line == '\n' || *line == '\t') line++;
		length = strcspn(line, " \n\t");
		if (length >= 9 && !memcmp(line, "bootslot=", 9)) {
			if (slot != -1 || length != 10 || (line[9] != 'a' && line[9] != 'b'))
				return -1;
			slot = line[9] - 'a';
		}
		line += length;
	}
	return slot;
}

enum sc_ab0_result sc_lk_ab0_plan(const sc_ab0_byte *image, size_t length,
		const struct sc_ab0_geometry *g, int booted_slot,
		unsigned int good_banks, struct sc_ab0_plan *plan)
{
	struct sc_ab0_plan next = {0};
	const sc_ab0_byte *reference = NULL;
	unsigned int retry, priority, success, other_priority, wanted, all;
	unsigned int i, j;
	if (!plan)
		return SC_AB0_BAD_ARGUMENT;
	memset(plan, 0, sizeof(*plan));
	if (!image || !g)
		return SC_AB0_BAD_ARGUMENT;
	/* Bounds also make copies * erase_bytes safe on 32-bit hosts. */
	if (!sc_lk_ab0_geometry_valid(g, length))
		return SC_AB0_BAD_GEOMETRY;
	if (booted_slot < 0 || booted_slot > 1 ||
	    !(g->allowed_slots & (1U << booted_slot)))
		return SC_AB0_SLOT_REFUSED;
	all = (1U << g->copies) - 1;
	if (good_banks != all)
		return SC_AB0_BAD_BANKS;
	priority = 8U + (unsigned int)booted_slot * 4U;
	retry = priority + 1U;
	success = priority + 2U;
	other_priority = 8U + (1U - (unsigned int)booted_slot) * 4U;
	for (i = 0; i < g->copies; i++) {
		const sc_ab0_byte *bank = image + i * g->erase_bytes;
		const sc_ab0_byte *record = bank + g->record_offset;
		if (erased(bank, g->erase_bytes)) {
			next.erased_mask |= 1U << i;
			continue;
		}
		/* Do not erase another vendor payload that happens to contain AB0. */
		if (!erased(bank, g->record_offset) ||
		    !erased(record + SC_AB0_RECORD_BYTES,
			    g->erase_bytes - g->record_offset - SC_AB0_RECORD_BYTES) ||
		    memcmp(record, sc_ab0_magic, sizeof(sc_ab0_magic)))
			return SC_AB0_BAD_FORMAT;
		next.valid_mask |= 1U << i;
		if (!reference) {
			reference = record;
			continue;
		}
		for (j = 0; j < SC_AB0_RECORD_BYTES; j++)
			if (j != retry && record[j] != reference[j])
				return SC_AB0_CONFLICT;
	}
	if (!reference)
		return SC_AB0_NO_VALID_COPY;
	if (reference[priority] <= reference[other_priority])
		return SC_AB0_NOT_PREFERRED;
	if (reference[success] != 1)
		return SC_AB0_NOT_SUCCESSFUL;
	memcpy(next.target, reference, SC_AB0_RECORD_BYTES);
	next.target[retry] = 0;
	wanted = next.erased_mask;
	for (i = 0; i < g->copies; i++)
		if ((next.valid_mask & (1U << i)) &&
		    image[i * g->erase_bytes + g->record_offset + retry])
			wanted |= 1U << i;
	/* Recreate an erased replica before risking the sole remaining valid
	 * replica. A transport must stop at its first failed erase/readback. */
	for (i = 0; i < g->copies; i++)
		if (next.erased_mask & (1U << i))
			next.order[next.write_count++] = i;
	for (i = 0; i < g->copies; i++)
		if ((wanted & next.valid_mask) & (1U << i))
			next.order[next.write_count++] = i;
	*plan = next;
	return SC_AB0_OK;
}
