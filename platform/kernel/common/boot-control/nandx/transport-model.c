/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual scope/backend + transaction; power, BBT and NAND IO are model boundaries. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include "transaction.h"
#include "lk-ab0-scope.h"
#ifndef EUCLEAN
#define EUCLEAN 117
#endif
static int task_a, task_b;
static void *current = &task_a;
struct nandx_desc { struct { u64 total_size; } info; };
static struct nandx_desc desc = {{0x1000000}}, *g_nandx = &desc;
void *memchr_inv(const void *bytes, int value, size_t length)
{ const u8 *p = bytes; while (length--) { if (*p != value) return (void *)p; p++; } return NULL; }
/* SCOPE */
#ifdef NATIVE_GUARD_SOURCE
static int e5_ubi_a_armed;
#define atomic_read(p) (*(p))
#define E5_SAFE_FIRST_ROW (0x13600000ULL/4096)
#define E5_SAFE_END_ROW (0x17600000ULL/4096)
struct nand_ops { u32 row; size_t len; u8 *data, *oob; };
/* GUARDS */
static void guard_scope(u64 offset, unsigned int bank, enum nandx_ab0_operation operation, u8 *data, u8 *oob)
{
	(void)bank;
	for(unsigned int owner=0;owner<2;owner++) for(unsigned int armed=0;armed<2;armed++) {
		current=owner?&task_b:&task_a;e5_ubi_a_armed=armed;
		struct nand_ops op={offset/4096,operation==NANDX_AB0_ERASE?262144:4096,data,oob};
		assert((operation==NANDX_AB0_ERASE?erase_guard(&op,1):write_guard(&op,1))==(owner?-EROFS:0));
		assert((operation==NANDX_AB0_ERASE?nandx_erase_guard(offset,262144):nandx_write_guard(offset,4096,data,oob))==(owner?-EROFS:0));
		assert((operation==NANDX_AB0_ERASE?erase_guard(&op,2):write_guard(&op,2))==-EROFS);
		op.row=E5_SAFE_FIRST_ROW;
		assert((operation==NANDX_AB0_ERASE?erase_guard(&op,1):write_guard(&op,1))==(armed?0:-EROFS));
		assert((operation==NANDX_AB0_ERASE?nandx_erase_guard(0x13600000,262144):nandx_write_guard(0x13600000,4096,data,oob))==(armed?0:-EPERM));
		op.row=0;
		assert((operation==NANDX_AB0_ERASE?erase_guard(&op,1):write_guard(&op,1))==-EROFS);
		assert((operation==NANDX_AB0_ERASE?nandx_erase_guard(0,262144):nandx_write_guard(0,4096,data,oob))==-EROFS);
	}
	current=&task_a;e5_ubi_a_armed=0;
}
#endif
struct nandx_nfc { struct { int unused; } info; };
struct mtd_info { void *priv; };
static struct nandx_nfc nfc;
static struct mtd_info master = {&nfc};
static u8 media[4*262144], initial[sizeof(media)], snapshot[sizeof(media)];
static u8 scratch[262144], raw[4352], page[4096];
static int held, power, operations, fail_at, error_sign, stopped_at, reads, erases, programs;
static int partial_kind, partial_at, mutations;
static unsigned int cases;
static int tick(void)
{ operations++; if (operations == fail_at) { stopped_at = operations; return error_sign; } return 0; }
static int nandx_get_device(struct mtd_info *mtd)
{
	assert(mtd == &master && !held && !power);
	int ret = tick(); if (ret) return ret < 0 ? ret : -EIO;
	held = power = 1; return 0;
}
static void nandx_release_device(struct mtd_info *mtd)
{ assert(mtd == &master && held && power && !nandx_ab0_scope.owner); held = power = 0; }
static unsigned int bank_at(u64 offset)
{ assert(held && power && offset >= 0x700000 && offset < 0x800000 && !(offset % 262144)); return (offset-0x700000)/262144; }
static int bbt_is_bad(void *info, u64 offset)
{ assert(info == &nfc.info); (void)bank_at(offset); return tick(); }
static int nandx_lk_ab0_read_bank(u64 offset, u8 *out, size_t bytes, u8 *temporary, size_t length)
{
	unsigned int bank = bank_at(offset); assert(out && bytes == 262144 && temporary == raw && length == 4352);
	int ret = tick(); if (ret) return ret < 0 ? ret : -EUCLEAN;
	reads++; memcpy(out, media+bank*262144, bytes); return 0;
}
static int nandx_erase(u64 offset, size_t bytes)
{
	unsigned int bank = bank_at(offset); assert(bytes == 262144);
	assert(nandx_ab0_allows(offset, bytes, true, NULL, NULL));
	int ret = tick(); if (ret) return ret;
	erases++; mutations++;
	if (partial_kind == 1 && mutations == partial_at) { memset(media+bank*262144, 255, bytes/2); stopped_at = operations; return -EIO; }
	memset(media+bank*262144, 255, bytes); return 0;
}
static int nandx_write(u8 *data, u8 *oob, u64 offset, size_t bytes)
{
	unsigned int bank = bank_at(offset); assert(bytes == 4096 && !oob);
	assert(nandx_ab0_allows(offset, bytes, false, data, oob));
	assert(!memchr_inv(media+bank*262144, 255, 262144));
	int ret = tick(); if (ret) return ret;
	programs++; mutations++;
	if (partial_kind == 2 && mutations == partial_at) { memcpy(media+bank*262144, data, 2052); stopped_at = operations; return -EIO; }
	memcpy(media+bank*262144, data, bytes); return 0;
}
/* BACKEND */
static struct nandx_ab0_backend backend = {&master, 0x700000, {262144,4096,2048,4,3}, raw, false};
static void initialize(unsigned int slot, unsigned int holes, unsigned int retries)
{
	const u8 record[16] = {0,65,66,48,255,255,255,255,15,0,1,17,14,99,1,23};
	memset(media,255,sizeof(media));
	for (unsigned int i = 0; i < 4; i++) {
		if (holes & (1U<<i)) continue;
		u8 *p = media+i*262144+2048; memcpy(p,record,16);
		p[8] = slot ? 14 : 15; p[12] = slot ? 15 : 14; p[9+slot*4] = retries;
	}
	memcpy(initial,media,sizeof(media));
	held = power = operations = stopped_at = reads = erases = programs = mutations = 0;
	current = &task_a; backend.held = false; assert(!nandx_ab0_scope.owner);
}
static int run(unsigned int slot)
{
	struct sc_ab0_tx_report report;
	int result = sc_lk_ab0_acknowledge(&nandx_ab0_operations,&backend,&backend.geometry,slot,
		snapshot,sizeof(snapshot),scratch,sizeof(scratch),page,sizeof(page),&report);
	assert(!held && !power && !backend.held && !nandx_ab0_scope.owner);
	if (stopped_at) assert(operations == stopped_at);
	if (!result) {
		for (unsigned int bank = 0; bank < 4; bank++) {
			const u8 *p = media+bank*262144; assert(p[2048+9+slot*4] == 0);
			assert(!memchr_inv(p,255,2048) && !memchr_inv(p+2064,255,262144-2064));
		}
	}
	cases++; return result;
}
static void scopes(void)
{
	struct sc_ab0_geometry g = {262144,4096,2048,4,3};
	u8 target[16] = {0,65,66,48,255,255,255,255,15,0,1,7,14,0,1,9}, oob[64];
	memset(page,255,sizeof(page));memcpy(page+2048,target,16);memset(oob,255,sizeof(oob));
	assert(!nandx_ab0_allows(0x700000,4096,false,page,NULL));cases++;
	assert(!nandx_ab0_begin(0x700000,&g,target)); assert(nandx_ab0_begin(0x700000,&g,target)==-EBUSY);cases++;
	for (unsigned int bank = 0; bank < 4; bank++) {
		u64 offset = 0x700000+(u64)bank*262144;
		assert(!nandx_ab0_arm(bank,NANDX_AB0_PROGRAM));
		assert(nandx_ab0_allows(offset,4096,false,page,oob));cases++;
#ifdef NATIVE_GUARD_SOURCE
		guard_scope(offset,bank,NANDX_AB0_PROGRAM,page,oob);cases+=4;
#endif
		for (unsigned int i = 0; i < 4096; i++) { page[i]^=1; assert(!nandx_ab0_allows(offset,4096,false,page,oob)); page[i]^=1; cases++; }
		for (unsigned int i = 0; i < 64; i++) { oob[i]=0; assert(!nandx_ab0_allows(offset,4096,false,page,oob)); oob[i]=255; cases++; }
		assert(!nandx_ab0_allows(offset+4096,4096,false,page,NULL));cases++;
		assert(!nandx_ab0_allows(offset,4095,false,page,NULL));cases++;
		assert(!nandx_ab0_allows(offset,262144,true,NULL,NULL));cases++;
		current=&task_b;assert(!nandx_ab0_allows(offset,4096,false,page,oob));assert(nandx_ab0_arm(bank,NANDX_AB0_ERASE)==-EPERM);assert(nandx_ab0_end()==-EPERM);nandx_ab0_idle();cases++;
		current=&task_a;assert(nandx_ab0_allows(offset,4096,false,page,oob));nandx_ab0_idle();cases++;
		assert(!nandx_ab0_arm(bank,NANDX_AB0_ERASE));assert(nandx_ab0_allows(offset,262144,true,NULL,NULL));
#ifdef NATIVE_GUARD_SOURCE
		guard_scope(offset,bank,NANDX_AB0_ERASE,NULL,NULL);cases+=4;
#endif
		assert(!nandx_ab0_allows(offset,4096,true,NULL,NULL));assert(!nandx_ab0_allows(offset,262144,true,page,NULL));cases++;
		nandx_ab0_idle();assert(!nandx_ab0_allows(offset,262144,true,NULL,NULL));cases++;
	}
	assert(nandx_ab0_arm(4,NANDX_AB0_PROGRAM)==-EINVAL);assert(nandx_ab0_arm(0,NANDX_AB0_NONE)==-EINVAL);cases++;
	assert(!nandx_ab0_end());assert(!nandx_ab0_allows(0x700000,4096,false,page,NULL));cases++;
	assert(nandx_ab0_begin(UINT64_MAX,&g,target)==-EINVAL);assert(!nandx_ab0_end());cases++;
}
int main(void)
{
	scopes(); fail_at=partial_kind=0;
	for (unsigned int slot=0;slot<2;slot++) for(unsigned int holes=0;holes<15;holes++) for(unsigned int retry=0;retry<3;retry++) {
		initialize(slot,holes,retry);assert(run(slot)==SC_AB0_TX_OK);
		/* Idempotent acknowledgement makes no NAND mutation. */
		initialize(slot,0,0);assert(!run(slot) && !erases && !programs);
	}
	initialize(0,0,3);assert(!run(0));int maximum=operations;
	for(int sign=0;sign<2;sign++) for(int point=1;point<=maximum;point++) {
		initialize(0,0,3);fail_at=point;error_sign=sign?1:-EIO;assert(run(0)!=SC_AB0_TX_OK);
	}
	fail_at=0;
	for (int kind=1;kind<=2;kind++) for(int mutation=kind;mutation<=8;mutation+=2) {
		initialize(0,0,3);partial_kind=kind;partial_at=mutation;assert(run(0)!=SC_AB0_TX_OK);
	}
	partial_kind=0;
	printf("PASS NANDX_TRANSPORT %u cases; NAND/PM/BBT boundaries modeled\n",cases);
}
