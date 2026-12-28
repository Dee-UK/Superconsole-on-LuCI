/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual stock lookup instructions; synthetic objects, no Linux or allocator. */
#include <stdint.h>
#include <stddef.h>
#include "extension-layout.h"
extern void *retained_ct_ext_find(const void *, unsigned int);
extern void retained_ct_alter_reply(void *, const void *);
struct guarded { unsigned char before[32], data[512], after[32]; } __attribute__((aligned(64)));
static struct guarded conn, extension;
static struct guarded saved_conn, saved_extension;
static unsigned int cases;
static unsigned int expected_trap;
static unsigned char tuple[40], saved_tuple[40];
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "EXTENSION_FAIL\n" : "EXTENSION_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{
	(void)far;
	/* Linux may resume a WARN_ON; this fixture ends at the warning boundary. */
	if (expected_trap && esr >> 26 == 0x3c && (esr & 0xffff) == 0x800 && elr == STOCK_CONFIRM_TRAP) {
		const unsigned char *a = (const void *)&conn, *b = (const void *)&saved_conn;
		for (size_t i = 0; i < sizeof(conn); i++) if (a[i] != b[i]) finish(1);
		out("RETAINED_CT_CONFIRMED_WARNING_PASS\n"); finish(0);
	}
	out("EXTENSION_EXCEPTION\n"); finish(1);
}
static void copy(void *to, const void *from, size_t size)
{ unsigned char *a = to; const unsigned char *b = from; while (size--) *a++ = *b++; }
static void same(const void *a, const void *b, size_t size)
{ const unsigned char *x = a, *y = b; while (size--) check(*x++ == *y++); }
static void reset(void)
{
	unsigned char *a = (void *)&conn, *b = (void *)&extension;
	for (size_t i = 0; i < sizeof(conn); i++) a[i] = b[i] = 0xa5;
	for (size_t i = 0; i < sizeof(conn.data); i++) conn.data[i] = extension.data[i] = 0;
}
static void ptr(size_t offset, const void *value)
{ uintptr_t p = (uintptr_t)value; copy(conn.data+offset, &p, sizeof(p)); }
void fixture_main(void)
{
	check(CT_BYTES <= sizeof(conn.data) && CT_EXT+8 <= CT_BYTES && EXT_OFFSETS+EXT_IDS < sizeof(extension.data));
	for (unsigned int upper = 0; upper < 2; upper++)
		for (unsigned int id = 0; id < EXT_IDS; id++)
			for (unsigned int value = 0; value <= 256; value++) {
				reset();
				/* Opposing pointer at the neighboring retained mark field makes a
				 * wrong conntrack field observable, even with an absent extension. */
				ptr(CT_EXT-8, extension.data+256);
				ptr(CT_EXT, value == 256 ? NULL : extension.data);
				extension.data[EXT_OFFSETS+id] = (unsigned char)value;
				copy(&saved_conn, &conn, sizeof(conn)); copy(&saved_extension, &extension, sizeof(extension));
				void *expected = value && value < 256 ? extension.data+value : NULL;
				check(retained_ct_ext_find(conn.data, id+(upper ? 256 : 0)) == expected);
				same(&conn, &saved_conn, sizeof(conn)); same(&extension, &saved_extension, sizeof(extension));
				cases++;
			}
	check(cases == 2U*EXT_IDS*257U);
	out("RETAINED_CT_EXTENSION_POINTERS_PASS\n");
	unsigned int replies = 0;
	/* The opaque master selects the branch that performs no helper assignment.
	 * The stock module's later relocated helper call is deliberately not entered. */
	for (unsigned int bit = 0; bit < 66; bit++) {
		if (bit == 3) continue;
		uint64_t status = bit == 64 ? 0 : bit == 65 ? ~8ULL : 1ULL << bit;
		for (unsigned int pattern = 0; pattern < 5; pattern++) {
			reset(); ptr(CT_MASTER, extension.data); ptr(CT_STATUS, (void *)(uintptr_t)status);
			for (size_t i = 0; i < sizeof(tuple); i++) tuple[i] = (unsigned char)(i*37+pattern*61);
			copy(saved_tuple, tuple, sizeof(tuple)); copy(&saved_conn, &conn, sizeof(conn));
			copy(saved_conn.data+CT_REPLY, tuple, sizeof(tuple));
			retained_ct_alter_reply(conn.data, tuple);
			same(&conn, &saved_conn, sizeof(conn)); same(tuple, saved_tuple, sizeof(tuple)); replies++;
		}
	}
	check(replies == 325); out("RETAINED_CT_REPLY_325_PASS\n");
	reset(); ptr(CT_MASTER, extension.data); ptr(CT_STATUS, (void *)(uintptr_t)8);
	copy(&saved_conn, &conn, sizeof(conn)); expected_trap = 1;
	retained_ct_alter_reply(conn.data, tuple); finish(1);
}
