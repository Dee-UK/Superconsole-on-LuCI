/* SPDX-License-Identifier: GPL-2.0 */
/* Exact lifecycle bodies; allocation and RCU are explicit fixture boundaries. */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
struct rcu_head { void (*callback)(struct rcu_head *); };
struct nft_pipapo_match { struct rcu_head rcu; unsigned int id; uint32_t elements; };
struct nft_pipapo { struct nft_pipapo_match *match, *clone; bool dirty; };
struct nft_set { struct nft_pipapo *private; bool locked; };
static bool live[32], fail_alloc, finalizing;
static unsigned int next_id, outstanding, alloc_attempts, element_destroys;
static uint32_t destroyed_elements;
static struct rcu_head *queued[32];
static unsigned int queued_count;

static void *nft_set_priv(const struct nft_set *set) { return set->private; }
static bool nft_pipapo_transaction_mutex_held(const struct nft_set *set) { return set->locked; }
#define rcu_dereference_protected(p, c) (CHECK_EXPR(c), (p))
#define CHECK_EXPR(x) ((x) ? (void)0 : (abort(), (void)0))
#define rcu_access_pointer(p) (p)
#define rcu_assign_pointer(p, v) ((p) = (v))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))

static struct nft_pipapo_match *allocate(uint32_t elements)
{
	struct nft_pipapo_match *m = calloc(1, sizeof(*m));
	CHECK(m && next_id < 32);
	m->id = next_id++; m->elements = elements;
	live[m->id] = true; outstanding++;
	return m;
}
static struct nft_pipapo_match *pipapo_clone(struct nft_pipapo_match *match)
{
	CHECK(!finalizing && match && live[match->id]);
	alloc_attempts++;
	return fail_alloc ? (void *)(intptr_t)-ENOMEM : allocate(match->elements);
}
static void pipapo_free_match(struct nft_pipapo_match *m)
{
	CHECK(m && !IS_ERR(m) && live[m->id]);
	live[m->id] = false; CHECK(outstanding); outstanding--; free(m);
}
static void pipapo_reclaim_match(struct rcu_head *head)
{
	struct nft_pipapo_match *m = (void *)((char *)head - offsetof(struct nft_pipapo_match, rcu));
	pipapo_free_match(m);
}
static void call_rcu(struct rcu_head *head, void (*callback)(struct rcu_head *))
{
	CHECK(queued_count < 32); head->callback = callback; queued[queued_count++] = head;
}
static void rcu_barrier(void)
{
	while (queued_count) {
		struct rcu_head *head = queued[--queued_count]; head->callback(head);
	}
}
static void nft_set_pipapo_match_destroy(const struct nft_set *set, struct nft_pipapo_match *match)
{
	(void)set; CHECK(match && live[match->id]);
	CHECK(!(destroyed_elements & match->elements));
	destroyed_elements |= match->elements; element_destroys++;
}

/* SOURCE_LIFECYCLE */

static void one(unsigned int seed, bool has_clone, bool dirty, bool oom, unsigned int action)
{
	CHECK(!outstanding && !queued_count);
	for (unsigned int i = 0; i < 32; i++) live[i] = false;
	next_id = alloc_attempts = element_destroys = 0; destroyed_elements = 0;
	fail_alloc = oom; finalizing = false;
	uint32_t original_elements = UINT32_C(1) << (seed % 30);
	uint32_t edited_elements = original_elements | (UINT32_C(1) << ((seed + 1) % 30));
	struct nft_pipapo_match *original = allocate(original_elements);
	struct nft_pipapo_match *working = has_clone ? allocate(edited_elements) : NULL;
	struct nft_pipapo p = { .match = original, .clone = working, .dirty = dirty };
	struct nft_set set = { .private = &p, .locked = true };
	if (seed & 1) {
		struct nft_pipapo_match *old = allocate(original_elements);
		call_rcu(&old->rcu, pipapo_reclaim_match);
	}
	uint32_t expected_destroyed;
	if (action == 0) {
		int result = nft_pipapo_prepare(&set);
		CHECK(result == ((!has_clone && oom) ? -ENOMEM : 0));
		CHECK(p.match == original && p.dirty == dirty);
		CHECK(alloc_attempts == (has_clone ? 0U : 1U));
		CHECK((p.clone != NULL) == (has_clone || !oom));
		finalizing = true; nft_pipapo_abort(&set); finalizing = false;
		CHECK(!p.clone && !p.dirty && !element_destroys);
		expected_destroyed = original_elements;
	} else if (action == 1) {
		unsigned int old_id = original->id;
		finalizing = true; nft_pipapo_commit(&set); finalizing = false;
		CHECK(!p.clone && !alloc_attempts && !element_destroys);
		CHECK(p.match == ((has_clone && dirty) ? working : original));
		CHECK(p.dirty == (has_clone ? false : dirty));
		/* A retired reader's old match must survive until the RCU boundary. */
		CHECK(live[old_id]);
		expected_destroyed = has_clone && dirty ? edited_elements : original_elements;
	} else if (action == 2) {
		finalizing = true; nft_pipapo_abort(&set); finalizing = false;
		CHECK(p.match == original && !p.clone && !p.dirty);
		CHECK(!alloc_attempts && !element_destroys);
		expected_destroyed = original_elements;
	} else {
		expected_destroyed = has_clone ? edited_elements : original_elements;
	}
	finalizing = true; nft_pipapo_destroy(&set); finalizing = false;
	CHECK(!p.match && !p.clone && !outstanding && !queued_count);
	CHECK(element_destroys == 1 && destroyed_elements == expected_destroyed);
}
int main(void)
{
	unsigned int cases = 0;
	for (unsigned int seed = 0; seed < 128; seed++)
		for (unsigned int clone = 0; clone < 2; clone++)
			for (unsigned int dirty = 0; dirty < 2; dirty++)
				for (unsigned int oom = 0; oom < 2; oom++)
					for (unsigned int action = 0; action < 4; action++) {
						one(seed, clone, dirty, oom, action); cases++;
					}
	printf("PASS %u exact lifecycle cases; modeled allocation/RCU boundaries only\n", cases);
	return 0;
}
