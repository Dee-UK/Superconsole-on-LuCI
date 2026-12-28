/* SPDX-License-Identifier: GPL-2.0-only */
/* A synchronous memory backend and fault oracle; contains no device access. */
#include "transaction.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
#ifndef MODEL_ERROR
#define MODEL_ERROR (-37)
#endif
#define ERROR MODEL_ERROR
enum fault { NONE, CALLBACK, STALE, DIRTY_ERASE, BAD_PROGRAM, EXTRA_PROGRAM,
	PARTIAL_ERASE_ERROR, PARTIAL_PROGRAM_ERROR, BEGIN_ERROR, END_ERROR,
	BAD_BANK, READ_ERROR, BOTH_ERRORS, LATE_BAD_BANK };
struct memory {
	struct sc_ab0_geometry g;
	unsigned char *media, *original;
	unsigned int locked, scope, begins, ends, erases, programs, operations;
	unsigned int trigger, fault_seen, writes_at_fault, next_bank;
	enum fault fault;
	struct sc_ab0_plan admitted;
};
static unsigned int cases;
static int callback(struct memory *m)
{
	m->operations++;
	if (m->fault == CALLBACK && m->operations == m->trigger) {
		m->fault_seen = 1;
		m->writes_at_fault = m->erases + m->programs;
		return ERROR;
	}
	return 0;
}
static unsigned int known_valid(struct memory *m)
{
	unsigned int valid = 0;
	static const unsigned char magic[8] = {0, 0x41, 0x42, 0x30, 255, 255, 255, 255};
	for (unsigned int bank = 0; bank < m->g.copies; bank++) {
		unsigned char *r = m->media + bank * m->g.erase_bytes + m->g.record_offset;
		if (!memcmp(r, magic, 8)) valid++;
	}
	return valid;
}
static int lock(void *ctx)
{
	struct memory *m = ctx; CHECK(!m->locked && !m->scope);
	if (callback(m)) return ERROR;
	m->locked = 1; return 0;
}
static void unlock(void *ctx)
{
	struct memory *m = ctx; CHECK(m->locked && !m->scope); m->locked = 0;
}
static int good(void *ctx, unsigned int bank)
{
	struct memory *m = ctx; CHECK(m->locked && bank < m->g.copies);
	if (callback(m)) return ERROR;
	if (m->fault == BAD_BANK && bank == m->g.copies - 1) return ERROR;
	if (m->fault == LATE_BAD_BANK && m->begins && bank == m->g.copies - 1) return ERROR;
	return 0;
}
static int read_bank(void *ctx, unsigned int bank, unsigned char *out, size_t length)
{
	struct memory *m = ctx;
	CHECK(m->locked && bank < m->g.copies && length == m->g.erase_bytes);
	if (callback(m)) return ERROR;
	if (m->fault == READ_ERROR && bank == m->g.copies - 1) return ERROR;
	memcpy(out, m->media + bank * length, length); return 0;
}
static int begin(void *ctx, const struct sc_ab0_geometry *g, const struct sc_ab0_plan *p)
{
	struct memory *m = ctx; CHECK(m->locked && !m->scope && p->write_count);
	CHECK(g->erase_bytes == m->g.erase_bytes && g->copies == m->g.copies);
	m->scope = 1; m->begins++; m->admitted = *p;
	if (callback(m) || m->fault == BEGIN_ERROR || m->fault == BOTH_ERRORS) return ERROR;
	if (m->fault == STALE) m->media[(m->g.copies - 1) * g->erase_bytes] = 0;
	return 0;
}
static int erase_bank(void *ctx, unsigned int bank)
{
	struct memory *m = ctx;
	CHECK(m->locked && m->scope && bank == m->admitted.order[m->next_bank]);
	CHECK(!m->fault_seen); m->erases++;
	if (callback(m)) return ERROR;
	unsigned char *dest = m->media + bank * m->g.erase_bytes;
	if (m->fault == PARTIAL_ERASE_ERROR) {
		memset(dest, 255, m->g.erase_bytes / 2); return ERROR;
	}
	memset(dest, 255, m->g.erase_bytes);
	CHECK(known_valid(m));
	if (m->fault == DIRTY_ERASE) dest[m->g.erase_bytes - 1] = 0;
	return 0;
}
static int program(void *ctx, unsigned int bank, const unsigned char *page, size_t length)
{
	struct memory *m = ctx;
	CHECK(m->locked && m->scope && bank == m->admitted.order[m->next_bank]);
	CHECK(length == m->g.page_bytes && !m->fault_seen);
	CHECK(!memcmp(page + m->g.record_offset, m->admitted.target, 16));
	for (size_t i = 0; i < length; i++)
		if (i < m->g.record_offset || i >= m->g.record_offset + 16) CHECK(page[i] == 255);
	m->programs++; if (callback(m)) return ERROR;
	unsigned char *dest = m->media + bank * m->g.erase_bytes;
	if (m->fault == PARTIAL_PROGRAM_ERROR) {
		memcpy(dest, page, m->g.record_offset + 4); return ERROR;
	}
	memcpy(dest, page, length); m->next_bank++;
	if (m->fault == BAD_PROGRAM) dest[m->g.record_offset + 3] ^= 1;
	if (m->fault == EXTRA_PROGRAM) dest[m->g.erase_bytes - 1] = 0;
	CHECK(known_valid(m)); return 0;
}
static int end(void *ctx)
{
	struct memory *m = ctx; CHECK(m->locked && m->scope); m->ends++; m->scope = 0;
	if (callback(m) || m->fault == END_ERROR || m->fault == BOTH_ERRORS) return ERROR;
	return 0;
}
static const struct sc_ab0_backend backend = { lock, unlock, good, read_bank, begin, erase_bank, program, end };
static void initialize(struct memory *m, unsigned int slot, unsigned int holes, unsigned int retries)
{
	static const unsigned char base[16] = {0, 0x41, 0x42, 0x30, 255, 255, 255, 255,
		15, 0, 1, 17, 14, 0, 1, 23};
	size_t length = m->g.copies * m->g.erase_bytes;
	memset(m->media, 255, length);
	for (unsigned int bank = 0; bank < m->g.copies; bank++) {
		if (holes & (1U << bank)) continue;
		unsigned char *r = m->media + bank * m->g.erase_bytes + m->g.record_offset;
		memcpy(r, base, 16); r[8] = slot ? 14 : 15; r[12] = slot ? 15 : 14;
		r[9 + slot * 4] = (retries >> (2 * bank)) & 3;
		/* Other slot's retry and both opaque bytes must survive. */
		r[9 + (1 - slot) * 4] = 99;
	}
	memcpy(m->original, m->media, length);
}
static unsigned int run(unsigned int slot, unsigned int holes, unsigned int retries,
		enum fault fault, unsigned int trigger, unsigned int physical)
{
	struct memory m = { .g = {64, 32, 8, 4, 3}, .fault = fault, .trigger = trigger };
	if (physical) m.g = (struct sc_ab0_geometry){262144, 4096, 2048, 4, 1};
	size_t length = m.g.copies * m.g.erase_bytes;
	unsigned char *snapshot = malloc(length), *scratch = malloc(m.g.erase_bytes), *page = malloc(m.g.page_bytes);
	m.media = malloc(length); m.original = malloc(length);
	CHECK(snapshot && scratch && page && m.media && m.original);
	initialize(&m, slot, holes, retries);
	struct sc_ab0_plan expected;
	enum sc_ab0_result planned = sc_lk_ab0_plan(m.original, length, &m.g, (int)slot, 15, &expected);
	struct sc_ab0_tx_report r;
	enum sc_ab0_tx_result result = sc_lk_ab0_acknowledge(&backend, &m, &m.g, (int)slot,
			snapshot, length, scratch, m.g.erase_bytes, page, m.g.page_bytes, &r);
	CHECK(!m.locked && !m.scope && m.begins == m.ends && result == r.result);
	if (planned != SC_AB0_OK) {
		CHECK(result == SC_AB0_TX_PLAN && r.planner_result == planned && !m.begins);
	} else if (!fault || (fault == CALLBACK && !m.fault_seen)) {
		CHECK(result == SC_AB0_TX_OK && !r.backend_error && !r.end_error);
		CHECK(m.erases == expected.write_count && m.programs == expected.write_count);
		for (unsigned int bank = 0; bank < m.g.copies; bank++) {
			unsigned char *data = m.media + bank * m.g.erase_bytes;
			CHECK(!memcmp(data + m.g.record_offset, expected.target, 16));
			for (size_t i = 0; i < m.g.erase_bytes; i++)
				if (i < m.g.record_offset || i >= m.g.record_offset + 16) CHECK(data[i] == 255);
		}
		CHECK(!memcmp(snapshot, m.media, length));
	} else {
		CHECK(result != SC_AB0_TX_OK);
		CHECK(known_valid(&m));
		if (fault == CALLBACK) {
			CHECK(m.erases + m.programs == m.writes_at_fault);
			CHECK(r.backend_error == ERROR || r.end_error == ERROR);
		}
		if (fault == STALE) CHECK(result == SC_AB0_TX_CHANGED && !m.erases && !m.programs);
		if (fault == DIRTY_ERASE) CHECK(result == SC_AB0_TX_NOT_ERASED && m.erases == 1 && !m.programs);
		if (fault == BAD_PROGRAM || fault == EXTRA_PROGRAM)
			CHECK(result == SC_AB0_TX_VERIFY && m.erases == 1 && m.programs == 1 && !r.completed_mask);
		if (fault == PARTIAL_ERASE_ERROR) CHECK(result == SC_AB0_TX_ERASE && m.erases == 1 && !m.programs);
		if (fault == PARTIAL_PROGRAM_ERROR) CHECK(result == SC_AB0_TX_PROGRAM && m.erases == 1 && m.programs == 1);
		if (fault == BEGIN_ERROR || fault == BOTH_ERRORS)
			CHECK(result == SC_AB0_TX_BEGIN && !m.erases && !m.programs && r.backend_error == ERROR);
		if (fault == END_ERROR || fault == BOTH_ERRORS) CHECK(r.end_error == ERROR);
		if (fault == END_ERROR) CHECK(result == SC_AB0_TX_END && r.completed_mask == 15);
		if (fault == BAD_BANK || fault == READ_ERROR)
			CHECK(!m.begins && !m.erases && !m.programs);
		if (fault == LATE_BAD_BANK) CHECK(result == SC_AB0_TX_BAD_BANK && !m.erases && !m.programs);
	}
	CHECK(!(r.completed_mask & ~r.attempted_mask));
	for (unsigned int bank = 0; bank < m.g.copies; bank++)
		if (r.completed_mask & (1U << bank)) {
			const unsigned char *data = m.media + bank * m.g.erase_bytes;
			CHECK(!memcmp(data + m.g.record_offset, expected.target, 16));
			CHECK(!memcmp(snapshot + bank * m.g.erase_bytes, data, m.g.erase_bytes));
		}
	if (!r.attempted_mask && fault != STALE) CHECK(!memcmp(m.media, m.original, length));
	unsigned int operations = m.operations;
	free(snapshot); free(scratch); free(page); free(m.media); free(m.original); cases++;
	return operations;
}
static void invalid(void)
{
	unsigned char snapshot[256], scratch[64], page[32];
	struct memory m = { .g = {64, 32, 8, 4, 3} };
	struct sc_ab0_tx_report report;
	struct sc_ab0_backend incomplete = backend; incomplete.program = NULL;
	CHECK(sc_lk_ab0_acknowledge(&incomplete, &m, &m.g, 0, snapshot, 256, scratch, 64, page, 32, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_acknowledge(&backend, &m, &m.g, 0, snapshot, 255, scratch, 64, page, 32, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_acknowledge(&backend, &m, &m.g, 0, snapshot, 256, scratch, 63, page, 32, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_acknowledge(&backend, &m, &m.g, 0, snapshot, 256, scratch, 64, page, 31, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_acknowledge(&backend, &m, NULL, 0, snapshot, 256, scratch, 64, page, 32, &report) == SC_AB0_TX_ARGUMENT);
	CHECK(sc_lk_ab0_acknowledge(&backend, &m, &m.g, 0, snapshot, 256, scratch, 64, page, 32, NULL) == SC_AB0_TX_ARGUMENT);
	CHECK(!m.operations); cases += 6;
}
static void selection(void)
{
	unsigned char media[256], original[256], snapshot[256], scratch[64], page[32];
	struct memory m = { .g = {64, 32, 8, 4, 1}, .media = media, .original = original };
	struct sc_ab0_tx_report r;
	int selected = -1;
#define SELECT(request) sc_lk_ab0_select(request, &selected, &backend, &m, &m.g, 0, \
	snapshot, sizeof(snapshot), scratch, sizeof(scratch), page, sizeof(page), &r)
	initialize(&m, 0, 0, 0);
	for (unsigned int i = 8; i < sizeof(media); i += 64)
		media[i+11] = media[i+13] = media[i+15] = 0;
	memcpy(original, media, sizeof(media));
	CHECK(SELECT(-1) == SC_AB0_TX_OK && selected == 0 && !m.erases);
	/* Reject every one-byte disagreement, including retry and update flags. */
	for (unsigned int i = 0; i < sizeof(media); i++) {
		media[i] ^= 1;
		CHECK(SELECT(1) == SC_AB0_TX_PLAN && !m.erases);
		media[i] ^= 1;
	}
	for (unsigned int i = 9; i <= 15; i++) {
		for (unsigned int b = 0; b < 4; b++)
			media[8+b*64+i] ^= 1;
		CHECK(SELECT(1) == SC_AB0_TX_PLAN && !m.erases);
		memcpy(media, original, sizeof(media));
	}
	CHECK(SELECT(2) == SC_AB0_TX_PLAN && !m.erases);
	CHECK(SELECT(1) == SC_AB0_TX_OK && m.programs == 4 && r.completed_mask == 15);
	for (unsigned int b = 0; b < 4; b++) {
		CHECK(m.admitted.order[b] == 3-b);
		CHECK(media[8+b*64+8] == 14 && media[8+b*64+12] == 15);
	}
	CHECK(SELECT(-1) == SC_AB0_TX_OK && selected == 1);
	CHECK(SELECT(1) == SC_AB0_TX_OK && m.programs == 4);
	m.next_bank = 0;
	CHECK(SELECT(0) == SC_AB0_TX_OK && m.programs == 8 && !memcmp(original, media, sizeof(media)));
	m.next_bank = 0;
	m.fault = PARTIAL_PROGRAM_ERROR;
	CHECK(SELECT(1) == SC_AB0_TX_PROGRAM && r.attempted_mask == 8 && !r.completed_mask);
	CHECK(!memcmp(original, media, 3*64) && SELECT(1) == SC_AB0_TX_PLAN && m.programs == 9);
#undef SELECT
}
int main(void)
{
	for (unsigned int slot = 0; slot < 2; slot++)
		for (unsigned int holes = 0; holes < 16; holes++)
			for (unsigned int retries = 0; retries < 256; retries++) run(slot, holes, retries, NONE, 0, 0);
	for (unsigned int slot = 0; slot < 2; slot++)
		for (unsigned int holes = 0; holes < 15; holes++) {
			unsigned int count = run(slot, holes, 255, NONE, 0, 0);
			for (unsigned int trigger = 1; trigger <= count + 1; trigger++) run(slot, holes, 255, CALLBACK, trigger, 0);
			for (enum fault fault = STALE; fault <= LATE_BAD_BANK; fault++) run(slot, holes, 255, fault, 0, 0);
		}
	run(0, 14, 255, NONE, 0, 1); run(0, 0, 255, EXTRA_PROGRAM, 0, 1);
	invalid();
	selection();
	printf("PASS %u boot-control transaction cases; memory backend only\n", cases);
	return 0;
}
