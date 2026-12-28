/* SPDX-License-Identifier: GPL-2.0-only */
/* Ordinary synthetic objects; only retained read/dispatch helpers execute. */
#include <stdint.h>
#include <stddef.h>
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern int memcmp(const void *, const void *, size_t);
extern int dev_get_iflink(const void *);
extern void *dev_get_by_index_rcu(const void *, int);
extern int nf_hook_slow(void *, const void *, const void *, unsigned int);
struct guarded { unsigned char before[64], data[2048], after[64]; } __attribute__((aligned(64)));
static struct guarded net, dev[2], table, ops, skb, state, hooks;
static unsigned int index_cases, hook_cases, called, start_index, stop_index, wrong;
static uintptr_t cookie[8];
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "INDEX_HOOK_FAIL\n" : "INDEX_HOOK_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{ (void)esr; (void)elr; (void)far; out("INDEX_HOOK_EXCEPTION\n"); finish(1); }
static void init(struct guarded *p) { memset(p, 0xa5, sizeof(*p)); memset(p->data, 0, sizeof(p->data)); }
static void guard(const struct guarded *p)
{ for (unsigned int i = 0; i < 64; i++) check(p->before[i] == 0xa5 && p->after[i] == 0xa5); }
static void ptr(void *data, size_t offset, const void *value)
{ uintptr_t p = (uintptr_t)value; memcpy((unsigned char *)data+offset, &p, sizeof(p)); }
static void u32(void *data, size_t offset, uint32_t value)
{ memcpy((unsigned char *)data+offset, &value, sizeof(value)); }
static int iflink(const void *p) { check(p == dev[0].data); return 777; }
static void indices(void)
{
	const unsigned int keys[] = {1, 2, 127, 128, 255, 256, 257, 511, 1023, 0x7fffffffU};
	for (unsigned int n = 0; n < sizeof(keys)/sizeof(keys[0]); n++) {
		unsigned int a = keys[n], b = a-256U;
		if (!b || b > 0x7fffffffU) b = a+256U;
		init(&net); init(&table); init(&ops); init(&dev[0]); init(&dev[1]);
		ptr(net.data, 304, table.data);
		u32(dev[0].data, 264, a); u32(dev[1].data, 264, b);
		u32(dev[0].data, 268, a ^ 0xffffffffU); u32(dev[1].data, 268, b ^ 0xffffffffU);
		ptr(table.data, (a & 255U)*8, dev[0].data+904);
		ptr(dev[0].data, 904, dev[1].data+904);
		check(dev_get_iflink(dev[0].data) == (int)a); index_cases++;
		ptr(dev[0].data, 504, ops.data);
		check(dev_get_iflink(dev[0].data) == (int)a); index_cases++;
		ptr(ops.data, 480, (const void *)(uintptr_t)iflink);
		check(dev_get_iflink(dev[0].data) == 777); index_cases++;
		check(dev_get_by_index_rcu(net.data, (int)a) == dev[0].data); index_cases++;
		check(dev_get_by_index_rcu(net.data, (int)b) == dev[1].data); index_cases++;
		check(dev_get_by_index_rcu(net.data, (int)(a ^ 1U)) == NULL); index_cases++;
		ptr(table.data, (a & 255U)*8, NULL);
		check(dev_get_by_index_rcu(net.data, (int)a) == NULL); index_cases++;
		guard(&net); guard(&table); guard(&ops); guard(&dev[0]); guard(&dev[1]);
	}
	out("RETAINED_IFINDEX_70_CASES_PASS\n");
}
static unsigned int callback(void *priv, void *packet, const void *hook_state)
{
	unsigned int index = start_index+called++;
	if (index >= 8 || priv != &cookie[index] || packet != skb.data || hook_state != state.data)
		wrong++;
	return index == stop_index ? 0x20002U : 0x10001U;
}
static void dispatch(void)
{
	unsigned char saved[2048];
	for (unsigned int count = 0; count <= 8; count++)
		for (unsigned int start = 0; start <= count; start++)
			for (unsigned int stop = 0; stop <= count; stop++) {
				init(&hooks); init(&skb); init(&state); memset(state.data, 0x3c, sizeof(state.data));
				memcpy(saved, state.data, sizeof(saved));
				uint16_t length = (uint16_t)count; memcpy(hooks.data, &length, sizeof(length));
				for (unsigned int i = 0; i < count; i++) {
					ptr(hooks.data, 8+i*16, (const void *)(uintptr_t)callback);
					ptr(hooks.data, 16+i*16, &cookie[i]);
				}
				called = wrong = 0; start_index = start; stop_index = stop;
				int consumed = stop >= start && stop < count;
				int result = nf_hook_slow(skb.data, state.data, hooks.data, start);
				check(result == (consumed ? 0 : 1));
				check(!wrong && called == (consumed ? stop-start+1 : count-start));
				check(!memcmp(saved, state.data, sizeof(saved)));
				guard(&hooks); guard(&skb); guard(&state); hook_cases++;
			}
	out("RETAINED_HOOK_DISPATCH_285_CASES_PASS\n");
}
void fixture_main(void)
{ indices(); dispatch(); check(index_cases == 70 && hook_cases == 285); finish(0); }
