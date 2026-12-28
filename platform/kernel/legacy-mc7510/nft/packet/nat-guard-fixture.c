/* SPDX-License-Identifier: GPL-2.0-only */
/* Unchanged stock NAT helper paths, synthetic objects; no Linux or allocation. */
#include <stdint.h>
#include <stddef.h>
#include "nat-guard-layout.h"
extern void *retained_nat_ext_add(void *);
extern unsigned int retained_nat_setup_info(void *, const void *, unsigned int);
struct guarded { unsigned char before[32], data[512], after[32]; } __attribute__((aligned(64)));
static struct guarded conn, extension, saved_conn, saved_extension;
static unsigned char task[2048], saved_task[2048];
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "NAT_GUARD_FAIL\n" : "NAT_GUARD_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{ (void)esr; (void)elr; (void)far; out("NAT_GUARD_EXCEPTION\n"); finish(1); }
static void copy(void *to, const void *from, size_t size)
{ unsigned char *a = to; const unsigned char *b = from; while (size--) *a++ = *b++; }
static void same(const void *a, const void *b, size_t size)
{ const unsigned char *x = a, *y = b; while (size--) check(*x++ == *y++); }
static void pointer(size_t offset, const void *value)
{ uintptr_t p = (uintptr_t)value; copy(conn.data+offset, &p, sizeof(p)); }
static void reset(void)
{
	unsigned char *a = (void *)&conn, *b = (void *)&extension;
	for (size_t i = 0; i < sizeof(conn); i++) a[i] = b[i] = 0xa5;
	for (size_t i = 0; i < sizeof(conn.data); i++) conn.data[i] = extension.data[i] = 0;
}
static uint64_t status(unsigned int pattern)
{ return pattern == 64 ? 0 : pattern == 65 ? UINT64_MAX : 1ULL << pattern; }
void fixture_main(void)
{
	check(CT_BYTES <= sizeof(conn.data) && CT_EXT+8 <= CT_BYTES && EXT_IDS > 1 && TASK_CANARY+8 <= sizeof(task));
	for (size_t i = 0; i < sizeof(task); i++) task[i] = (unsigned char)(i*37+11);
	copy(saved_task, task, sizeof(task));
	/* Only the native stack-protector read uses this synthetic thread pointer. */
	__asm__ volatile("msr sp_el0, %0" :: "r"(task) : "memory");
	unsigned int cases = 0;
	for (unsigned int pattern = 0; pattern < 66; pattern++)
		for (unsigned int value = 0; value <= 256; value++) {
			reset();
			pointer(CT_EXT-8, extension.data+256); /* opposing neighboring field */
			pointer(CT_EXT, value == 256 ? NULL : extension.data);
			for (unsigned int id = 0; id < EXT_IDS; id++) extension.data[EXT_OFFSETS+id] = (unsigned char)(193+id);
			extension.data[EXT_OFFSETS+1] = (unsigned char)value;
			uint64_t flags = status(pattern);
			/* Missing storage plus confirmed state selects the no-allocation path.
			 * Unconfirmed missing-extension allocation is deliberately not run. */
			if (!value || value == 256) flags |= 8;
			pointer(CT_STATUS, (void *)(uintptr_t)flags);
			copy(&saved_conn, &conn, sizeof(conn)); copy(&saved_extension, &extension, sizeof(extension));
			void *expected = value && value < 256 ? extension.data+value : NULL;
			check(retained_nat_ext_add(conn.data) == expected);
			same(&conn, &saved_conn, sizeof(conn)); same(&extension, &saved_extension, sizeof(extension));
			cases++;
		}
	check(cases == 16962); out("RETAINED_NAT_EXTENSION_16962_PASS\n");
	cases = 0;
	for (unsigned int pattern = 0; pattern < 66; pattern++)
		for (unsigned int manip = 0; manip < 2; manip++) {
			reset(); pointer(CT_STATUS, (void *)(uintptr_t)(status(pattern)|8));
			/* Poison net/master/ext pointers: confirmed setup returns before them. */
			pointer(CT_NET, (void *)(uintptr_t)0xdeadc0de);
			pointer(CT_EXT, (void *)(uintptr_t)0xbad0c0de);
			copy(&saved_conn, &conn, sizeof(conn));
			check(retained_nat_setup_info(conn.data, NULL, manip) == 1);
			same(&conn, &saved_conn, sizeof(conn)); same(task, saved_task, sizeof(task)); cases++;
		}
	check(cases == 132); out("RETAINED_NAT_CONFIRMED_132_PASS\n"); finish(0);
}
