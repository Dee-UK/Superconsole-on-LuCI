/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_AB0_CONTROL_H
#define SC_AB0_CONTROL_H
#include "transaction.h"

/* One-byte NVMEM contract v1: read 1 while acknowledgement/replica repair is
 * pending, 0 when complete; write exactly 0 at offset 0 to acknowledge.
 * No slot, address, record or erase command is accepted from userspace.
 * The native caller derives booted_slot from trusted boot parameters, keeps
 * this context immutable and serializes calls sharing its scratch buffers.
 */
struct sc_ab0_control {
	const struct sc_ab0_backend *backend;
	void *context;
	const struct sc_ab0_geometry *geometry;
	int booted_slot;
	sc_ab0_byte *snapshot, *scratch, *page;
	size_t snapshot_bytes, scratch_bytes, page_bytes;
};
int sc_lk_ab0_control_valid(const struct sc_ab0_control *control);
enum sc_ab0_tx_result sc_lk_ab0_control_read(const struct sc_ab0_control *control,
		size_t offset, sc_ab0_byte *value, size_t bytes, struct sc_ab0_tx_report *report);
/* authorised is exactly 1 only after the native caller's initial-namespace
 * capability check. This argument is internal, never a userspace parameter. */
enum sc_ab0_tx_result sc_lk_ab0_control_write(const struct sc_ab0_control *control,
		size_t offset, const sc_ab0_byte *value, size_t bytes, int authorised,
		struct sc_ab0_tx_report *report);
#endif
