/* SPDX-License-Identifier: GPL-2.0-only */
/* Non-final references only: never invoke a destructor, allocator or queue. */
#include <stdint.h>
#include <stddef.h>
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern int memcmp(const void *, const void *, size_t);
extern int nf_hook_slow(void *, const void *, const void *, unsigned int);
extern void kfree_skb(void *);
extern void *retained_ip_rcv_core(void *, void *);
extern int retained_ipv4_hook(unsigned int, const void *, void *, const void *, const void *);
struct guarded { unsigned char before[64], data[2048], after[64]; } __attribute__((aligned(64)));
static struct guarded packet, state, hooks;
static unsigned int called, first, last, wrong, verdict, drop_cases, type_cases;
static uintptr_t cookies[8];
static struct { unsigned char before[64], data[4096], after[64]; } hook_net;
struct hook_state_reference {
	unsigned int hook;
	unsigned char pf, padding[3];
	const void *in, *out, *sk, *net, *okfn;
};
_Static_assert(sizeof(struct hook_state_reference) == 48, "compiler-reference hook state size");
static unsigned int expected_hook, state_cases;
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "PACKET_DROP_FAIL\n" : "PACKET_DROP_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{ (void)esr; (void)elr; (void)far; out("PACKET_DROP_EXCEPTION\n"); finish(1); }
static void init(struct guarded *p) { memset(p, 0xa5, sizeof(*p)); memset(p->data, 0x5a, sizeof(p->data)); }
static void guard(const struct guarded *p)
{ for (unsigned int i = 0; i < 64; i++) check(p->before[i] == 0xa5 && p->after[i] == 0xa5); }
static void ptr(void *p, size_t off, const void *value)
{ uintptr_t v = (uintptr_t)value; memcpy((unsigned char *)p+off, &v, sizeof(v)); }
static void u32(void *p, size_t off, uint32_t value) { memcpy((unsigned char *)p+off, &value, sizeof(value)); }
static unsigned int callback(void *priv, void *skb, const void *st)
{
	unsigned int n = first+called++;
	if (n >= 8 || priv != &cookies[n] || skb != packet.data || st != state.data) wrong++;
	return n == last ? verdict : 0x10001U;
}
static void drops(void)
{
	unsigned char expected[2048], saved_state[2048];
	const unsigned int errors[] = {0, 13, 32767};
	kfree_skb(NULL);
	for (unsigned int e = 0; e < 3; e++)
		for (unsigned int count = 0; count <= 8; count++)
			for (unsigned int start = 0; start <= count; start++)
				for (unsigned int stop = 0; stop <= count; stop++) {
					init(&packet); init(&state); init(&hooks);
					u32(packet.data, 212, 3); memcpy(expected, packet.data, sizeof(expected));
					memcpy(saved_state, state.data, sizeof(saved_state));
					uint16_t length = (uint16_t)count; memcpy(hooks.data, &length, sizeof(length));
					for (unsigned int i = 0; i < count; i++) {
						ptr(hooks.data, 8+i*16, (const void *)(uintptr_t)callback);
						ptr(hooks.data, 16+i*16, &cookies[i]);
					}
					first = start; last = stop; called = wrong = 0; verdict = errors[e]<<16;
					int consumed = stop >= start && stop < count;
					int result = nf_hook_slow(packet.data, state.data, hooks.data, start);
					check(result == (consumed ? -(int)(errors[e] ? errors[e] : 1) : 1));
					check(!wrong && called == (consumed ? stop-start+1 : count-start));
					if (consumed) u32(expected, 212, 2);
					check(!memcmp(expected, packet.data, sizeof(expected)));
					check(!memcmp(saved_state, state.data, sizeof(saved_state)));
					guard(&packet); guard(&state); guard(&hooks); drop_cases++;
				}
	out("RETAINED_DROP_855_CASES_PASS\n");
}
static void otherhost(void)
{
	unsigned char expected[2048];
	for (unsigned int high = 0; high < 32; high++)
		for (unsigned int users = 2; users <= 9; users++) {
			init(&packet); packet.data[128] = (unsigned char)((high<<3)|3);
			u32(packet.data, 212, users); memcpy(expected, packet.data, sizeof(expected));
			/* NULL is deliberate: this precise early branch must not read a net. */
			check(retained_ip_rcv_core(packet.data, NULL) == NULL);
			u32(expected, 212, users-1);
			check(!memcmp(expected, packet.data, sizeof(expected))); guard(&packet); type_cases++;
		}
	out("RETAINED_OTHERHOST_256_CASES_PASS\n");
}
static unsigned int state_callback(void *priv, void *skb, const void *st)
{
	const struct hook_state_reference *s = st;
	unsigned int n = called++;
	check(n < 8 && priv == &cookies[n] && skb == packet.data);
	check(s->hook == expected_hook && s->pf == 2 && s->in == state.data);
	check(s->out == NULL && s->sk == NULL && s->net == hook_net.data);
	check(s->okfn == &cookies[7]);
	return n == last ? 2 : 1;
}
static void states(void)
{
	unsigned char expected[2048];
	for (unsigned int hook = 0; hook < 5; hook++)
		for (unsigned int count = 0; count <= 8; count++)
			for (unsigned int stop = 0; stop <= count; stop++) {
				init(&packet); init(&state); init(&hooks);
				memcpy(expected, packet.data, sizeof(expected));
				memset(&hook_net, 0xa5, sizeof(hook_net)); memset(hook_net.data, 0, sizeof(hook_net.data));
				uint16_t length = (uint16_t)count; memcpy(hooks.data, &length, sizeof(length));
				ptr(hook_net.data, 0x940+hook*8, hooks.data);
				for (unsigned int i = 0; i < count; i++) {
					ptr(hooks.data, 8+i*16, (const void *)(uintptr_t)state_callback);
					ptr(hooks.data, 16+i*16, &cookies[i]);
				}
				last = stop; called = 0; expected_hook = hook;
				int result = retained_ipv4_hook(hook, hook_net.data, packet.data, state.data, &cookies[7]);
				check(result == (stop < count ? 0 : 1) && called == (stop < count ? stop+1 : count));
				check(!memcmp(expected, packet.data, sizeof(expected)));
				for (unsigned int i = 0; i < 64; i++) check(hook_net.before[i] == 0xa5 && hook_net.after[i] == 0xa5);
				guard(&packet); guard(&state); guard(&hooks); state_cases++;
			}
	out("RETAINED_IPV4_HOOK_STATE_225_CASES_PASS\n");
}
void fixture_main(void)
{ drops(); otherhost(); states(); check(drop_cases == 855 && type_cases == 256 && state_cases == 225); finish(0); }
