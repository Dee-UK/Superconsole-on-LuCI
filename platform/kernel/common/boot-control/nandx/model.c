/* SPDX-License-Identifier: GPL-2.0-only */
/* Native controller reads/raw erased-page verification are modeled boundaries. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#ifndef EUCLEAN
#define EUCLEAN 117
#endif
typedef uint8_t u8;
typedef uint64_t u64;
enum { NANDX_IDLE, NANDX_WRITE };
struct nfi_base { bool ecc_en, bad_mark_swap_en, randomize_en; struct { unsigned sector_spare_size; } nfi; };
struct nand_base { struct nfi_base *nfi; };
struct nand_chip { void *nand; unsigned page_size, block_size, block_pages, sector_size, sector_spare_size, oob_size; };
struct nandx_desc { struct nand_chip *chip; bool ecc_en, multi_en; unsigned min_write_pages, ops_len, ops_current, mode;
	struct { unsigned ecc_strength; u64 total_size; } info; };
static struct nfi_base controller;
static struct nand_base base;
static struct nand_chip chip;
static struct nandx_desc state, *g_nandx;
static u8 bank[262144], scratch[4352];
static int erased, fail_at, error, calls, dirty_oob, stale_page, dirty_raw;
static unsigned int cases;
#define nfi_to_base(p) (p)
void *memchr_inv(const void *p, int value, size_t bytes)
{ const u8 *b = p; while (bytes--) { if (*b != value) return (void *)b; b++; } return NULL; }
int nandx_read(u8 *data, u8 *oob, u64 offset, size_t bytes)
{
	assert(offset == 262144 && ++calls <= 2);
	if (calls == fail_at) return error;
	assert((calls == 1 && data == bank && !oob && bytes == sizeof(bank)) ||
	       (calls == 2 && data == scratch && oob && bytes == 4096));
	memset(data, 0xff, bytes); if (!erased) data[2048] = 0;
	if (oob) {
		memset(oob, 0xff, 64); if (dirty_oob >= 0) oob[dirty_oob] = 0;
		if (stale_page >= 0) data[stale_page] ^= 1;
	}
	return 0;
}
int e5_safe_erased_row(struct nand_chip *c, uint32_t row, u8 *data)
{
	assert(c == &chip && data == scratch && row >= 64 && row < 128);
	assert(row == (unsigned)(64+(erased ? 0 : 1)+calls-2)); calls++;
	if (calls == fail_at) return error;
	return (int)(row-64) == dirty_raw ? -EUCLEAN : 0;
}
/* NATIVE */
static void reset(int empty)
{
	controller = (struct nfi_base) { true, true, false, {32} };
	base.nfi = &controller;
	chip = (struct nand_chip) { &base, 4096, 262144, 64, 512, 32, 64 };
	state = (struct nandx_desc) { &chip, true, false, 1, 64, 0, NANDX_IDLE, {12, 1024*1024} };
	g_nandx = &state; erased = empty; calls = fail_at = 0; error = -74;
	dirty_oob = stale_page = dirty_raw = -1;
}
static int run(void)
{ cases++; return nandx_lk_ab0_read_bank(262144, bank, sizeof(bank), scratch, sizeof(scratch)); }
int main(void)
{
	for (int empty = 0; empty < 2; empty++) {
		reset(empty); assert(!run() && calls == (empty ? 66 : 65));
		for (int sign = 0; sign < 2; sign++)
			for (int at = 1; at <= (empty ? 66 : 65); at++) {
				reset(empty); fail_at = at; error = sign ? 1 : -74;
				assert(run() == (sign ? -EUCLEAN : -74) && calls == at);
			}
		for (int byte = 0; byte < 64; byte++) {
			reset(empty); dirty_oob = byte;
			assert(run() == -EUCLEAN && calls == 2);
		}
		for (int page = empty ? 0 : 1; page < 64; page++) {
			reset(empty); dirty_raw = page;
			assert(run() == -EUCLEAN && calls == 3+page-(empty ? 0 : 1));
		}
		for (int byte = 0; byte < 4096; byte += 2047) {
			reset(empty); stale_page = byte;
			assert(run() == -ESTALE && calls == 2);
		}
	}
	for (unsigned int bad = 0; bad < 15; bad++) {
		reset(0);
		switch (bad) {
		case 0: state.ecc_en = false; break;
		case 1: controller.ecc_en = false; break;
		case 2: controller.bad_mark_swap_en = false; break;
		case 3: controller.randomize_en = true; break;
		case 4: state.multi_en = true; break;
		case 5: state.min_write_pages = 2; break;
		case 6: chip.page_size = 2048; break;
		case 7: chip.block_size = 131072; break;
		case 8: chip.block_pages = 128; break;
		case 9: chip.sector_size = 1024; break;
		case 10: chip.sector_spare_size = 64; break;
		case 11: controller.nfi.sector_spare_size = 64; break;
		case 12: chip.oob_size = 16; break;
		case 13: state.info.ecc_strength = 8; break;
		case 14: state.ops_len = 63; break;
		}
		assert(run() == -EOPNOTSUPP && !calls);
	}
	reset(0); state.ops_current = 1; assert(run() == -EBUSY && !calls && state.ops_current == 1);
	reset(0); state.mode = NANDX_WRITE; assert(run() == -EBUSY && !calls && state.mode == NANDX_WRITE);
	reset(0); g_nandx = NULL; assert(run() == -ENODEV && !calls);
	reset(0); state.chip = NULL; assert(run() == -ENODEV && !calls);
	reset(0); chip.nand = NULL; assert(run() == -ENODEV && !calls);
	reset(0); base.nfi = NULL; assert(run() == -ENODEV && !calls);
	for (unsigned int arg = 0; arg < 8; arg++) {
		reset(0); cases++;
		if (arg == 5) state.info.total_size = 1;
		if (arg == 7) state.info.total_size = UINT64_MAX;
		u64 offset = arg == 4 ? 1 : arg == 6 ? 1024*1024 : arg == 7 ? (1ULL << 44) : 262144;
		int ret = nandx_lk_ab0_read_bank(offset, arg == 0 ? NULL : bank,
			arg == 2 ? sizeof(bank)-1 : sizeof(bank), arg == 1 ? NULL : scratch,
			arg == 3 ? sizeof(scratch)-1 : sizeof(scratch));
		assert(ret == -EINVAL && !calls);
	}
	printf("PASS NANDX_AB0_PREFLIGHT %u cases; read/raw-controller boundaries modeled\n", cases);
}
