/* SPDX-License-Identifier: GPL-2.0-only */
/* Ordinary-memory planner oracle; this executable contains no device I/O. */
#include "lk-ab0.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
static const unsigned char magic[8] = {0, 0x41, 0x42, 0x30, 255, 255, 255, 255};
static unsigned int cases;
static unsigned int bits(unsigned int n)
{
	unsigned int count = 0;
	while (n) { count += n & 1; n >>= 1; }
	return count;
}
static void record(unsigned char *r, unsigned int slot)
{
	memcpy(r, magic, 8);
	for (unsigned int i = 8; i < 16; i++) r[i] = 0;
	r[8] = slot ? 14 : 15; r[12] = slot ? 15 : 14;
	r[10] = r[14] = 1; r[11] = 2; r[15] = 3;
}
static void matrix(void)
{
	struct sc_ab0_geometry g = {64, 32, 8, 4, 3};
	unsigned char image[256], snapshot[256], simulation[256], base[16];
	for (unsigned int slot = 0; slot < 2; slot++)
		for (unsigned int holes = 0; holes < 16; holes++)
			for (unsigned int retries = 0; retries < 256; retries++) {
				unsigned int retry = 9 + slot * 4, wanted = holes;
				struct sc_ab0_plan p;
				record(base, slot); memset(image, 255, sizeof(image));
				for (unsigned int i = 0; i < 4; i++) {
					unsigned int value = (retries >> (i * 2)) & 3;
					if (holes & (1U << i)) continue;
					memcpy(image + i * 64 + 8, base, 16);
					image[i * 64 + 8 + retry] = (unsigned char)value;
					if (value) wanted |= 1U << i;
				}
				memcpy(snapshot, image, sizeof(image));
				enum sc_ab0_result result = sc_lk_ab0_plan(image, sizeof(image), &g, (int)slot, 15, &p);
				CHECK(!memcmp(snapshot, image, sizeof(image))); cases++;
				if (holes == 15) { CHECK(result == SC_AB0_NO_VALID_COPY && !p.write_count); continue; }
				CHECK(result == SC_AB0_OK && p.write_count == bits(wanted));
				CHECK(p.valid_mask == (15U ^ holes) && p.erased_mask == holes);
				for (unsigned int i = 0; i < 16; i++) CHECK(p.target[i] == (i == retry ? 0 : base[i]));
				unsigned int seen = 0, valid = 15U ^ holes;
				memcpy(simulation, image, sizeof(image));
				for (unsigned int i = 0; i < p.write_count; i++) {
					unsigned int bank = p.order[i];
					CHECK(bank < 4 && !(seen & (1U << bank)) && (wanted & (1U << bank)));
					seen |= 1U << bank;
					/* Stop after any erase or completed program: at least one
					 * previously valid record remains. No NAND atomicity assumed. */
					valid &= ~(1U << bank); CHECK(valid);
					memset(simulation + bank * 64, 255, 64);
					memcpy(simulation + bank * 64 + 8, p.target, 16);
					valid |= 1U << bank;
				}
				CHECK(seen == wanted && valid == 15);
				CHECK(sc_lk_ab0_plan(simulation, sizeof(simulation), &g, (int)slot, 15, &p) == SC_AB0_OK);
				CHECK(!p.write_count);
			}
}
static void refusals(void)
{
	struct sc_ab0_geometry g = {64, 32, 8, 4, 1};
	unsigned char image[256], snapshot[256], base[16];
	struct sc_ab0_plan p;
	record(base, 0); memset(image, 255, sizeof(image));
	for (unsigned int i = 0; i < 4; i++) memcpy(image + i * 64 + 8, base, 16);
	memcpy(snapshot, image, sizeof(image));
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, -1, 15, &p) == SC_AB0_SLOT_REFUSED);
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 1, 15, &p) == SC_AB0_SLOT_REFUSED);
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 2, 15, &p) == SC_AB0_SLOT_REFUSED);
	for (unsigned int mask = 0; mask < 15; mask++)
		CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, mask, &p) == SC_AB0_BAD_BANKS);
	for (unsigned int i = 0; i < sizeof(image); i++) {
		unsigned int in_record = i % 64 >= 8 && i % 64 < 24;
		if (in_record) continue;
		image[i] = 0;
		CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, 15, &p) == SC_AB0_BAD_FORMAT);
		CHECK(!p.write_count); image[i] = 255; cases++;
	}
	for (unsigned int byte = 0; byte < 16; byte++) {
		if (byte == 9) continue;
		image[64 + 8 + byte] ^= 1;
		CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, 15, &p) != SC_AB0_OK);
		CHECK(!p.write_count); image[64 + 8 + byte] ^= 1; cases++;
	}
	for (unsigned int i = 0; i < 4; i++) image[i * 64 + 8 + 10] = 0;
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, 15, &p) == SC_AB0_NOT_SUCCESSFUL);
	memcpy(image, snapshot, sizeof(image));
	for (unsigned int i = 0; i < 4; i++) image[i * 64 + 8 + 8] = 14;
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, 15, &p) == SC_AB0_NOT_PREFERRED);
	memcpy(image, snapshot, sizeof(image));
	CHECK(sc_lk_ab0_plan(image, sizeof(image)-1, &g, 0, 15, &p) == SC_AB0_BAD_GEOMETRY);
	CHECK(sc_lk_ab0_plan(NULL, sizeof(image), &g, 0, 15, &p) == SC_AB0_BAD_ARGUMENT);
	CHECK(sc_lk_ab0_plan(image, sizeof(image), NULL, 0, 15, &p) == SC_AB0_BAD_ARGUMENT);
	CHECK(sc_lk_ab0_plan(image, sizeof(image), &g, 0, 15, NULL) == SC_AB0_BAD_ARGUMENT);
	for (unsigned int kind = 0; kind < 8; kind++) {
		struct sc_ab0_geometry bad = g;
		if (kind == 0) bad.copies = 1;
		if (kind == 1) bad.copies = 9;
		if (kind == 2) bad.erase_bytes = (size_t)-1;
		if (kind == 3) bad.page_bytes = 0;
		if (kind == 4) bad.page_bytes = 128;
		if (kind == 5) bad.record_offset = (size_t)-1;
		if (kind == 6) bad.allowed_slots = 4;
		if (kind == 7) bad.erase_bytes = 63;
		CHECK(sc_lk_ab0_plan(image, sizeof(image), &bad, 0, 15, &p) == SC_AB0_BAD_GEOMETRY);
	}
}
static void physical_geometry(void)
{
	struct sc_ab0_geometry g = {262144, 4096, 2048, 4, 1};
	size_t length = 4 * g.erase_bytes;
	unsigned char *image = malloc(length), base[16];
	struct sc_ab0_plan p;
	CHECK(image); record(base, 0); base[9] = 255;
	memset(image, 255, length);
	for (unsigned int i = 0; i < 4; i++) memcpy(image + i * g.erase_bytes + g.record_offset, base, 16);
	CHECK(sc_lk_ab0_plan(image, length, &g, 0, 15, &p) == SC_AB0_OK && p.write_count == 4);
	CHECK(p.target[9] == 0 && !memcmp(p.target + 10, base + 10, 6));
	free(image); cases++;
}
static void geometry_variants(void)
{
	unsigned char image[512], base[16];
	for (unsigned int copies = 2; copies <= 8; copies++)
		for (unsigned int slot = 0; slot < 2; slot++)
			for (unsigned int holes = 0; holes < (1U << copies); holes++) {
				struct sc_ab0_geometry g = {64, 16, 0, copies, 3};
				struct sc_ab0_plan p;
				unsigned int all = (1U << copies) - 1, valid = all ^ holes;
				record(base, slot); base[9 + slot * 4] = 255;
				memset(image, 255, sizeof(image));
				for (unsigned int i = 0; i < copies; i++)
					if (!(holes & (1U << i))) memcpy(image + i * 64, base, 16);
				enum sc_ab0_result result = sc_lk_ab0_plan(image, copies * 64, &g, (int)slot, all, &p);
				cases++;
				if (!valid) { CHECK(result == SC_AB0_NO_VALID_COPY); continue; }
				CHECK(result == SC_AB0_OK && p.write_count == copies);
				for (unsigned int i = 0; i < p.write_count; i++) {
					CHECK(p.order[i] < copies);
					valid &= ~(1U << p.order[i]); CHECK(valid);
					valid |= 1U << p.order[i];
				}
				CHECK(valid == all);
			}
}
int main(void)
{
	CHECK(sc_lk_ab0_booted_slot("console=x bootslot=a root=trusted") == 0);
	CHECK(sc_lk_ab0_booted_slot("\tbootslot=b\n") == 1);
	const char *bad[] = {NULL, "", "console=x", "xbootslot=a", "bootslot=ab", "bootslot=",
		"bootslot=\"a\"", "bootslot=a bootslot=a", "bootslot=a bootslot=b", "bootslot=c bootslot=a",
		"other=\"x bootslot=a y\"", "bootslot=a other='text'"};
	for (unsigned int i = 0; i < sizeof(bad)/sizeof(bad[0]); i++)
		CHECK(sc_lk_ab0_booted_slot(bad[i]) == -1);
	matrix(); refusals(); physical_geometry(); geometry_variants();
	printf("PASS %u boot-control planner cases; ordinary-memory erase/program prefixes only\n", cases);
	return 0;
}
