/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_AB0_NATIVE_NVMEM_H
#define SC_AB0_NATIVE_NVMEM_H
#include "transaction.h"
struct device;
struct device_node;
/* Optional built-in frontend. Transport owns ctx until devres has unregistered
 * NVMEM. Call only after validating the selected board, exact media geometry,
 * ECC/OOB and scoped backend. Registration grants no ordinary MTD write access.
 * node optionally associates the logical provider with its transport DT child.
 * Frozen cohorts do not select the optional NAND transport. */
int sc_lk_ab0_nvmem_register(struct device *dev, const struct sc_ab0_geometry *geometry,
		const struct sc_ab0_backend *backend, void *ctx, struct device_node *node);
#endif
