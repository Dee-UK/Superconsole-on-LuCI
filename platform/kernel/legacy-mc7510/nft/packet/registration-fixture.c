/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual retained helpers, synthetic objects. No allocator, scheduler or RCU. */
#include <stdint.h>
#include <stddef.h>
#include "registration-layout.h"
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern int memcmp(const void *, const void *, size_t);
extern int retained_ops_init(const void *, void *);
extern void retained_ops_exit_list(const void *, void *);
extern void __mutex_init(void *, const char *, void *);
extern void *copy_net_ns(unsigned long, void *, void *);
extern void retained_put_net(void *);
struct guarded { unsigned char before[32], data[128], after[32]; } __attribute__((aligned(64)));
static struct guarded ops, net, head, lock;
static unsigned char saved_ops[128], saved_net[128], saved_head[128];
static int result, called, batch_called;
static void out(const char *s) { volatile uint32_t *uart = (void *)0x9000000; while (*s) *uart = (unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "REGISTRATION_FAIL\n" : "REGISTRATION_ALL_PASS\n");
	register uint64_t x0 __asm__("x0") = 0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{ (void)esr; (void)elr; (void)far; out("REGISTRATION_EXCEPTION\n"); finish(1); }
static void init(struct guarded *p) { memset(p, 0xa5, sizeof(*p)); memset(p->data, 0, sizeof(p->data)); }
static void guard(const struct guarded *p)
{ for (unsigned int i = 0; i < 32; i++) check(p->before[i] == 0xa5 && p->after[i] == 0xa5); }
static void ptr(void *data, size_t offset, const void *value)
{ uintptr_t p = (uintptr_t)value; memcpy((unsigned char *)data+offset, &p, sizeof(p)); }
static uintptr_t word(const void *data, size_t offset)
{ uintptr_t p; memcpy(&p, (const unsigned char *)data+offset, sizeof(p)); return p; }
static int init_callback(void *p) { check(p == net.data); called++; return result; }
static void unexpected_exit(void *p) { (void)p; finish(1); }
static void batch_callback(void *p) { check(p == head.data); batch_called++; }
static void initialization(void)
{
	/* NULL id (including nonzero size), or id with zero size: no allocation.
	 * Failing callbacks exercise only the native kfree(NULL) return branch. */
	for (unsigned int shape = 0; shape < 3; shape++)
		for (unsigned int callback = 0; callback < 4; callback++) {
			unsigned int id = 7;
			init(&ops); init(&net); called = 0;
			if (shape == 1) ptr(ops.data, PER_SIZE, (void *)(uintptr_t)104);
			if (shape == 2) ptr(ops.data, PER_ID, &id);
			result = callback == 2 ? -22 : callback == 3 ? -12 : 0;
			if (callback) ptr(ops.data, PER_INIT, (void *)(uintptr_t)init_callback);
			memcpy(saved_ops, ops.data, sizeof(saved_ops)); memcpy(saved_net, net.data, sizeof(saved_net));
			check(retained_ops_init(ops.data, net.data) == result);
			check(called == (callback != 0) && id == 7);
			check(!memcmp(saved_ops, ops.data, sizeof(saved_ops)) && !memcmp(saved_net, net.data, sizeof(saved_net)));
			guard(&ops); guard(&net);
		}
	out("RETAINED_PERNET_INIT_12_PASS\n");
}
static void teardown(void)
{
	for (unsigned int shape = 0; shape < 5; shape++) {
		init(&ops); init(&head); init(&net); batch_called = 0;
		ptr(head.data, 0, head.data); ptr(head.data, 8, head.data);
		if (shape & 1) ptr(ops.data, PER_EXIT, (void *)(uintptr_t)unexpected_exit);
		if ((shape & 2) || shape == 4) ptr(ops.data, PER_BATCH, (void *)(uintptr_t)batch_callback);
		if (shape == 4) {
			/* Batch-only path passes an opaque nonempty list, without iteration. */
			ptr(head.data, 0, net.data+48); ptr(head.data, 8, net.data+48);
			ptr(net.data, 48, head.data); ptr(net.data, 56, head.data);
		}
		memcpy(saved_ops, ops.data, sizeof(saved_ops)); memcpy(saved_head, head.data, sizeof(saved_head));
		memcpy(saved_net, net.data, sizeof(saved_net));
		retained_ops_exit_list(ops.data, head.data);
		check(batch_called == ((shape & 2) != 0 || shape == 4));
		check(!memcmp(saved_ops, ops.data, sizeof(saved_ops)) && !memcmp(saved_head, head.data, sizeof(saved_head)));
		check(!memcmp(saved_net, net.data, sizeof(saved_net))); guard(&ops); guard(&head); guard(&net);
	}
	out("RETAINED_PERNET_EXIT_5_PASS\n");
}
static void mutex_initialization(void)
{
	init(&lock); memset(lock.data, 0x5a, sizeof(lock.data));
	__mutex_init(lock.data+32, "fixture", NULL);
	check(word(lock.data, 32+MUTEX_OWNER) == 0);
	for (unsigned int i = 0; i < 4; i++) check(!lock.data[32+MUTEX_WAIT_LOCK+i] && !lock.data[32+MUTEX_OSQ+i]);
	check(word(lock.data, 32+MUTEX_WAIT_LIST) == (uintptr_t)(lock.data+32+MUTEX_WAIT_LIST));
	check(word(lock.data, 40+MUTEX_WAIT_LIST) == (uintptr_t)(lock.data+32+MUTEX_WAIT_LIST));
	for (unsigned int i = 0; i < sizeof(lock.data); i++) if (i < 32 || i >= 32+MUTEX_BYTES) check(lock.data[i] == 0x5a);
	guard(&lock); out("RETAINED_MUTEX_INIT_PASS\n");
}
static void namespace_references(void)
{
	for (uint32_t count = 2; count <= 9; count++) {
		init(&net); memcpy(net.data+NET_COUNT, &count, sizeof(count));
		memcpy(saved_net, net.data, sizeof(saved_net));
		check(copy_net_ns(0, NULL, net.data) == net.data);
		uint32_t observed; memcpy(&observed, net.data+NET_COUNT, sizeof(observed));
		check(observed == count+1);
		retained_put_net(net.data);
		check(!memcmp(saved_net, net.data, sizeof(saved_net))); guard(&net);
	}
	out("RETAINED_NET_REFERENCE_8_PASS\n");
}
void fixture_main(void) { initialization(); teardown(); mutex_initialization(); namespace_references(); finish(0); }
