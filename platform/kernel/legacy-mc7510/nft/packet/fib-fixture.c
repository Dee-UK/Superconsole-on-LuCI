/* SPDX-License-Identifier: GPL-2.0-only */
/* Exact prepared consumer versus retained dev_get_flags, synthetic objects only. */
#include <stdint.h>
#include <stddef.h>
#include "fib-constants.h"
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern unsigned int dev_get_flags(const void *);
extern int sc_fib_loopback54(const void *, const void *);
extern int sc_fib_native_loopback54(const void *, const void *);
static struct guarded { unsigned char before[64], data[2048], after[64]; } __attribute__((aligned(64))) device, packet;
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int failed)
{
	out(failed ? "FIB_DEVICE_FAIL\n" : "FIB_DEVICE_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{
	(void)esr; (void)elr; (void)far; out("FIB_DEVICE_EXCEPTION\n"); finish(1);
}
static void guard(const struct guarded *g)
{
	for (unsigned int i = 0; i < 64; i++) check(g->before[i] == 0xa5 && g->after[i] == 0xa5);
}
void fixture_main(void)
{
	const uint32_t values[] = {0, SC_LOOPBACK, 1, SC_LOOPBACK | 1, 0xffffffffU, 0xffffffffU ^ SC_LOOPBACK};
	check(SC_NATIVE_FLAGS != 536 && SC_NATIVE_FLAGS + 4 <= sizeof(device.data) && SC_HOST_PACKET == 0);
	for (unsigned int n = 0; n < sizeof(values)/sizeof(values[0]); n++)
		for (unsigned int poison = 0; poison < 16; poison++) {
			uint32_t actual = values[n], other = (poison << 8) | ((actual ^ SC_LOOPBACK) & SC_LOOPBACK);
			memset(&device, 0xa5, sizeof(device)); memset(&packet, 0xa5, sizeof(packet));
			memset(device.data, 0, sizeof(device.data)); memset(packet.data, 0, sizeof(packet.data));
			memcpy(device.data + 536, &actual, sizeof(actual));
			memcpy(device.data + SC_NATIVE_FLAGS, &other, sizeof(other));
			unsigned int observed = !!(dev_get_flags(device.data) & SC_LOOPBACK);
			check(observed == !!(actual & SC_LOOPBACK));
			check(sc_fib_loopback54(packet.data, device.data) == (int)observed);
			check(sc_fib_native_loopback54(packet.data, device.data) == (int)!observed);
			guard(&device); guard(&packet);
		}
	out("RETAINED_FIB_DEVICE_FLAGS_96_CASES_PASS\n"); finish(0);
}
