/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_LK_AB0_H
#define SC_LK_AB0_H
#ifdef __KERNEL__
#include <linux/types.h>
typedef u8 sc_ab0_byte;
#else
#include <stddef.h>
#include <stdint.h>
typedef uint8_t sc_ab0_byte;
#endif

#define SC_AB0_RECORD_BYTES 16U
#define SC_AB0_MAX_COPIES 8U

/* Geometry and permitted slots are board selections, never unit identifiers. */
struct sc_ab0_geometry {
	size_t erase_bytes, page_bytes, record_offset;
	unsigned int copies, allowed_slots;
};
enum sc_ab0_result {
	SC_AB0_OK, SC_AB0_BAD_ARGUMENT, SC_AB0_BAD_GEOMETRY, SC_AB0_BAD_BANKS,
	SC_AB0_SLOT_REFUSED, SC_AB0_BAD_FORMAT, SC_AB0_NO_VALID_COPY,
	SC_AB0_CONFLICT, SC_AB0_NOT_PREFERRED, SC_AB0_NOT_SUCCESSFUL
};
struct sc_ab0_plan {
	sc_ab0_byte target[SC_AB0_RECORD_BYTES];
	unsigned int valid_mask, erased_mask, write_count;
	unsigned int order[SC_AB0_MAX_COPIES];
};

/* Shared arithmetic bounds; no media or slot state is inspected. */
int sc_lk_ab0_geometry_valid(const struct sc_ab0_geometry *geometry, size_t length);

/* Pure read-only planner; image, geometry and output must be disjoint objects.
 * A future transport must independently serialize,
 * obtain the actual booted slot, validate NAND geometry/bad blocks/ECC and
 * revalidate preimages. This API authorises no device write. */
enum sc_ab0_result sc_lk_ab0_plan(const sc_ab0_byte *image, size_t length,
		const struct sc_ab0_geometry *geometry, int booted_slot,
		unsigned int good_banks, struct sc_ab0_plan *plan);
/* Unquoted command lines only, exactly one bootslot=a|b token. Rejects any
 * quotes, missing or ambiguous input. A native frontend may use Linux's parser. */
int sc_lk_ab0_booted_slot(const char *command_line);
#endif
