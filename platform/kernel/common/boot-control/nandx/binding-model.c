/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual binding helpers; OF/MTD/devres are explicit modeled boundaries. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lk-ab0.h"
typedef uint64_t u64;
typedef uint32_t u32;
typedef uint8_t u8;
#define GFP_KERNEL 0
#define MTD_NANDFLASH 4
#define MTD_WRITEABLE 0x400
#define IS_ERR(p) ((intptr_t)(p) < 0)
#define PTR_ERR(p) ((int)(intptr_t)(p))
struct device_node {
	struct device_node *next, *children;
	unsigned int missing, refs, record, slots;
	bool available, compatible;
	u64 base, length;
};
struct action { void (*fn)(void *); void *arg; };
struct device { struct device_node *of_node; struct action actions[8]; unsigned int count; bool group; };
struct platform_device { struct device dev; };
struct nandx_nfc { bool ab0_resources; };
struct mtd_info { unsigned int type, flags, writesize, erasesize; u64 size, offset; void *priv; struct mtd_info *master; };
struct nandx_ab0_backend { struct mtd_info *master; u64 base; struct sc_ab0_geometry geometry; u8 *scratch; bool held; };
struct sc_ab0_backend { int unused; };
static const struct sc_ab0_backend nandx_ab0_operations;
static struct mtd_info partition;
static unsigned int fail_at, calls, allocated, refs, providers, stopped, put_count, sequence, stop_seq, put_seq, cases;
static bool fail(void) { return ++calls == fail_at; }
static void put_mtd_device(void *p) { assert(p == &partition && refs); refs--; put_count++; put_seq = ++sequence; }
static void free_resource(void *p) { assert(allocated); allocated--; free(p); }
static void *devres_open_group(struct device *dev, void *id, int flags)
{ (void)flags; assert(!dev->group && !dev->count); if (fail()) return NULL; dev->group = true; return id; }
static void *devm_kzalloc(struct device *dev, size_t size, int flags)
{
	(void)flags; if (fail()) return NULL; void *p = calloc(1, size); assert(p && dev->count < 8);
	allocated++; dev->actions[dev->count++] = (struct action){free_resource, p}; return p;
}
#define devm_kmalloc devm_kzalloc
static int devm_add_action_or_reset(struct device *dev, void (*fn)(void *), void *arg)
{ if (fail()) { fn(arg); return -ENOMEM; } assert(dev->count < 8); dev->actions[dev->count++] = (struct action){fn, arg}; return 0; }
static void devres_close_group(struct device *dev, void *id) { (void)id; assert(dev->group); }
static void devres_release_group(struct device *dev, void *id)
{
	(void)id; assert(dev->group);
	while (dev->count) { struct action a = dev->actions[--dev->count]; a.fn(a.arg); }
	dev->group = false;
}
static void stop_provider(void *p)
{
	struct nandx_ab0_backend *b = p;
	assert(providers && allocated == 2 && refs == 1 && b->scratch && b->master);
	providers--; stopped++; stop_seq = ++sequence;
}
static int sc_lk_ab0_nvmem_register(struct device *dev, const struct sc_ab0_geometry *g,
		const struct sc_ab0_backend *ops, void *ctx, struct device_node *node)
{
	assert(g->copies >= 2 && ops == &nandx_ab0_operations && ctx && node);
	if (fail()) return -EIO;
	providers++; return devm_add_action_or_reset(dev, stop_provider, ctx);
}
static struct mtd_info *get_mtd_device_nm(const char *label)
{ assert(!strcmp(label, "misc")); if (!partition.master) return (void *)(intptr_t)-ENODEV; refs++; return &partition; }
static struct mtd_info *mtd_get_master(struct mtd_info *p) { return p->master; }
static u64 mtd_get_master_ofs(struct mtd_info *p, u64 ofs) { return p->offset + ofs; }
static int of_property_read_string(struct device_node *n, const char *key, const char **out)
{ assert(!strcmp(key, "mediatek,partition-label")); if (n->missing & 1) return -EINVAL; *out = "misc"; return 0; }
static int of_property_read_u64(struct device_node *n, const char *key, u64 *out)
{
	unsigned int bit = !strcmp(key, "mediatek,partition-offset") ? 2 : 4;
	assert(bit == 2 || !strcmp(key, "mediatek,partition-size")); if (n->missing & bit) return -EINVAL;
	*out = bit == 2 ? n->base : n->length; return 0;
}
static int of_property_read_u32(struct device_node *n, const char *key, u32 *out)
{
	unsigned int bit = !strcmp(key, "mediatek,record-offset") ? 8 : 16;
	assert(bit == 8 || !strcmp(key, "mediatek,acknowledge-slots")); if (n->missing & bit) return -EINVAL;
	*out = bit == 8 ? n->record : n->slots; return 0;
}
static struct device_node *of_node_get(struct device_node *n) { if (n) n->refs++; return n; }
static void of_node_put(struct device_node *n) { if (n) { assert(n->refs); n->refs--; } }
static struct device_node *next_node(struct device_node *p, struct device_node *prev)
{
	struct device_node *n = prev ? prev->next : p->children; of_node_put(prev);
	while (n && !n->available) n = n->next;
	return of_node_get(n);
}
#define for_each_available_child_of_node(p, n) for (n = next_node(p, NULL); n; n = next_node(p, n))
static bool of_device_is_compatible(struct device_node *n, const char *s)
{ assert(!strcmp(s, "mediatek,lk-ab0-nandx")); return n->compatible; }

/* BINDING */

static struct nandx_nfc nfc;
static struct mtd_info master, other;
static struct platform_device pdev;
static struct device_node root, nodes[4];
static void reset(unsigned int failure)
{
	assert(!allocated && !refs && !providers && !pdev.dev.count && !pdev.dev.group);
	fail_at = failure; calls = stopped = put_count = sequence = stop_seq = put_seq = 0;
	memset(&nfc, 0, sizeof(nfc)); memset(&pdev, 0, sizeof(pdev)); memset(&root, 0, sizeof(root));
	for (unsigned int i = 0; i < 4; i++) {
		assert(!nodes[i].refs); nodes[i] = (struct device_node){.available = true, .compatible = true,
			.base = 0x700000, .length = 0x100000, .record = 2048, .slots = 1};
	}
	master = (struct mtd_info){.type = MTD_NANDFLASH, .writesize = 4096, .erasesize = 262144,
		.size = 0x20000000, .priv = &nfc};
	partition = master; partition.master = &master; partition.offset = 0x700000; partition.size = 0x100000;
	root.children = nodes; pdev.dev.of_node = &root;
}
static void finish(bool success)
{
	if (success) {
		assert(nfc.ab0_resources && providers == 1 && allocated == 2 && refs == 1);
		nandx_ab0_detach(&pdev, &master);
		assert(stopped == 1 && stop_seq < put_seq);
	}
	nandx_ab0_detach(&pdev, &master); /* idempotent removal */
	assert(!nfc.ab0_resources && !allocated && !refs && !providers && !pdev.dev.group && !pdev.dev.count);
	for (unsigned int i = 0; i < 4; i++) assert(!nodes[i].refs);
	cases++;
}
int main(void)
{
	(void)mtd_get_master;
	for (unsigned int failure = 0; failure <= 6; failure++) {
		reset(failure); int ret = nandx_ab0_attach(&pdev, &master);
		assert(failure ? ret < 0 : ret == 0); finish(!failure);
	}
	for (unsigned int missing = 1; missing < 32; missing++) {
		reset(0); nodes[0].missing = missing; assert(nandx_ab0_attach(&pdev, &master) == -EINVAL); finish(false);
	}
	for (unsigned int fault = 0; fault < 18; fault++) {
		reset(0);
		switch (fault) {
		case 0: master.type = 0; break;
		case 1: master.writesize = 2048; break;
		case 2: master.erasesize = 131072; break;
		case 3: nodes[0].length = 262144; break;
		case 4: nodes[0].length = 9 * 262144; break;
		case 5: nodes[0].length++; break;
		case 6: nodes[0].base++; break;
		case 7: master.size = 1; break;
		case 8: nodes[0].base = UINT64_MAX & ~((u64)262143); break;
		case 9: nodes[0].record = 4090; break;
		case 10: nodes[0].slots = 0; break;
		case 11: nodes[0].slots = 4; break;
		case 12: partition.master = &other; break;
		case 13: partition.offset += 262144; break;
		case 14: partition.size -= 262144; break;
		case 15: partition.writesize = 2048; break;
		case 16: master.flags = MTD_WRITEABLE; break;
		case 17: partition.flags = MTD_WRITEABLE; break;
		}
		assert(nandx_ab0_attach(&pdev, &master) < 0); finish(false);
	}
	reset(0); partition.master = NULL; assert(nandx_ab0_attach(&pdev, &master) == -ENODEV); finish(false);
	for (unsigned int kind = 0; kind < 4; kind++) {
		reset(0); nodes[0].next = &nodes[1];
		if (kind == 0) nodes[1].available = false;
		if (kind == 1) nodes[1].compatible = false;
		if (kind < 2) { assert(!nandx_ab0_attach(&pdev, &master)); finish(true); }
		else {
			if (kind == 3) nodes[0].available = nodes[1].available = false;
			assert(nandx_ab0_attach(&pdev, &master) == (kind == 3 ? 0 : -EINVAL)); finish(false);
		}
	}
	printf("PASS NANDX_BINDING %u cases; actual binding bodies, modeled OF/MTD/devres\n", cases);
	return 0;
}
