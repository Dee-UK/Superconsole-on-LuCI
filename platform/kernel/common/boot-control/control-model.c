/* SPDX-License-Identifier: GPL-2.0-only */
/* Reuse the existing independent memory/media fault oracle, never real NAND. */
#define main transaction_model_main
#include "transaction-model.c"
#undef main
#include "control.h"

static unsigned int control_cases;
static void controls(unsigned int slot, unsigned int holes, unsigned int retries,
		enum fault fault, unsigned int trigger, int physical)
{
	struct memory m = {.g = {64, 32, 8, 4, 3}, .fault = fault, .trigger = trigger};
	if (physical) m.g = (struct sc_ab0_geometry){262144, 4096, 2048, 4, 1};
	size_t bytes = m.g.copies * m.g.erase_bytes;
	m.media = malloc(bytes); m.original = malloc(bytes);
	struct sc_ab0_control c = {.backend = &backend, .context = &m, .geometry = &m.g,
		.booted_slot = (int)slot, .snapshot = malloc(bytes), .scratch = malloc(m.g.erase_bytes),
		.page = malloc(m.g.page_bytes), .snapshot_bytes = bytes,
		.scratch_bytes = m.g.erase_bytes, .page_bytes = m.g.page_bytes};
	CHECK(m.media && m.original && c.snapshot && c.scratch && c.page);
	initialize(&m, slot, holes, retries);
	struct sc_ab0_plan plan;
	enum sc_ab0_result planned = sc_lk_ab0_plan(m.media, bytes, &m.g, (int)slot, 15, &plan);
	unsigned char value = 0xa5;
	struct sc_ab0_tx_report report;
	enum sc_ab0_tx_result result = sc_lk_ab0_control_read(&c, 0, &value, 1, &report);
	CHECK(result == report.result && !m.locked && !m.scope);
	CHECK(!m.begins && !m.ends && !m.erases && !m.programs);
	CHECK(!memcmp(m.media, m.original, bytes));
	if (fault) {
		CHECK(result != SC_AB0_TX_OK && value == 0xa5);
		CHECK(report.backend_error == ERROR);
	} else if (planned != SC_AB0_OK) {
		CHECK(result == SC_AB0_TX_PLAN && report.planner_result == planned && value == 0xa5);
	} else {
		CHECK(result == SC_AB0_TX_OK && value == !!plan.write_count);
		value = 0;
		CHECK(sc_lk_ab0_control_write(&c, 0, &value, 1, 1, &report) == SC_AB0_TX_OK);
		CHECK(m.erases == plan.write_count && m.programs == plan.write_count);
		/* A repeated acknowledgement/read must perform no further media writes. */
		unsigned int erases = m.erases, programs = m.programs;
		CHECK(sc_lk_ab0_control_read(&c, 0, &value, 1, &report) == SC_AB0_TX_OK && value == 0);
		CHECK(sc_lk_ab0_control_write(&c, 0, &value, 1, 1, &report) == SC_AB0_TX_OK);
		CHECK(m.erases == erases && m.programs == programs && m.begins == m.ends);
	}
	free(c.snapshot); free(c.scratch); free(c.page); free(m.media); free(m.original);
	control_cases++;
}

static void requests(void)
{
	struct memory m = {.g = {64, 32, 8, 4, 3}};
	unsigned char media[256], original[256], snapshot[256], scratch[64], page[32], value;
	m.media = media; m.original = original; initialize(&m, 0, 0, 3);
	struct sc_ab0_control c = {.backend = &backend, .context = &m, .geometry = &m.g,
		.booted_slot = 0, .snapshot = snapshot, .scratch = scratch, .page = page,
		.snapshot_bytes = 256, .scratch_bytes = 64, .page_bytes = 32};
	struct sc_ab0_tx_report report;
	CHECK(sc_lk_ab0_control_valid(&c));
	for (unsigned int n = 1; n < 256; n++) {
		value = (unsigned char)n;
		CHECK(sc_lk_ab0_control_write(&c, 0, &value, 1, 1, &report) == SC_AB0_TX_ARGUMENT);
		control_cases++;
	}
	value = 0;
	for (int permission = -2; permission <= 3; permission++) {
		if (permission == 1) continue;
		CHECK(sc_lk_ab0_control_write(&c, 0, &value, 1, permission, &report) == SC_AB0_TX_AUTHORIZATION);
		control_cases++;
	}
	for (unsigned int offset = 0; offset < 18; offset++)
		for (unsigned int bytes = 0; bytes < 18; bytes++) {
			if (!offset && bytes == 1) continue;
			CHECK(sc_lk_ab0_control_write(&c, offset, &value, bytes, 1, &report) == SC_AB0_TX_ARGUMENT);
			CHECK(sc_lk_ab0_control_read(&c, offset, &value, bytes, &report) == SC_AB0_TX_ARGUMENT);
			control_cases += 2;
		}
	CHECK(sc_lk_ab0_control_write(&c, 0, NULL, 1, 1, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_control_read(&c, 0, NULL, 1, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_control_write(&c, 0, &value, 1, 1, NULL) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_control_read(&c, 0, &value, 1, NULL) == SC_AB0_TX_ARGUMENT);
	control_cases += 4;
	for (unsigned int variant = 0; variant < 9; variant++) {
		struct sc_ab0_control bad = c;
		struct sc_ab0_backend incomplete = backend;
		switch (variant) {
		case 0: bad.booted_slot = -1; break;
		case 1: bad.booted_slot = 2; break;
		case 2: bad.snapshot_bytes--; break;
		case 3: bad.scratch_bytes--; break;
		case 4: bad.page_bytes--; break;
		case 5: bad.geometry = NULL; break;
		case 6: bad.snapshot = NULL; break;
		case 7: bad.backend = NULL; break;
		case 8: incomplete.end = NULL; bad.backend = &incomplete; break;
		}
		CHECK(!sc_lk_ab0_control_valid(&bad));
		CHECK(sc_lk_ab0_control_write(&bad, 0, &value, 1, 1, &report) == SC_AB0_TX_ARGUMENT);
		CHECK(sc_lk_ab0_control_read(&bad, 0, &value, 1, &report) == SC_AB0_TX_ARGUMENT);
		control_cases += 2;
	}
	/* Every refusal must precede even the lock callback. */
	CHECK(!m.operations && !m.begins && !m.ends && !m.erases && !m.programs);
	CHECK(!memcmp(m.media, m.original, sizeof(media)));
}

int main(void)
{
	requests();
	for (unsigned int slot = 0; slot < 2; slot++)
		for (unsigned int holes = 0; holes < 16; holes++)
			for (unsigned int retries = 0; retries < 4; retries++)
				controls(slot, holes, retries*85, NONE, 0, 0);
	for (unsigned int trigger = 1; trigger <= 9; trigger++)
		controls(0, 0, 255, CALLBACK, trigger, 0);
	controls(0, 0, 255, BAD_BANK, 0, 0);
	controls(0, 0, 255, READ_ERROR, 0, 0);
	controls(0, 8, 255, NONE, 0, 1);
	printf("PASS %u boot-control request/query cases; memory backend only\n", control_cases);
	return 0;
}
