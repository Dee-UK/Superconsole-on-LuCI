/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual prepared probe; Linux PM/MTD publication are modeled boundaries. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <stdint.h>
struct device { int kobj; };
struct resources { int min_oob_req, nand_type; };
struct nandx_nfc { struct resources *res; int clk, info, lock; };
struct mtd_info { unsigned int flags; void *priv; };
struct platform_device { struct device dev; void *data; };
enum nand_type { NAND_TEST };
static int usage, allocations, warnings, partitions, provider, fault, optional_error;
static bool active, enabled, clocks, registered;
static int e5_ubi_arm_fops, mtk_nand_attr_group;
static const char *const part_types[] = {"pmtpart", "ofpart", NULL};
#define CONFIG_SC_LK_AB0_NANDX 1
#define IS_ENABLED(x) 0
#define MTD_WRITEABLE 0x400
#define NFI_CTRL_IOCON 1
#define NFI_CTRL_DMA 2
#define NFI_CTRL_ECC 3
#define NFI_CTRL_BAD_MARK_SWAP 4
#define DMA_BIT_MASK(x) (x)
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#define dev_warn(...) (warnings++)
static void *mem_alloc(size_t n, size_t size) { allocations++; return calloc(n, size); }
static void mem_free(void *p) { assert(allocations); allocations--; free(p); }
static int get_nand_type_by_trap(struct platform_device *p, enum nand_type *t)
{ (void)p; *t = NAND_TEST; return 0; }
static int get_platform_res(struct platform_device *p, struct nandx_nfc *n, int t)
{ (void)p; (void)t; n->res = mem_alloc(1, sizeof(*n->res)); return 0; }
static int dma_set_mask(struct device *d, int mask) { (void)d; assert(mask == 32); return 0; }
static int nandx_enable_clk(int *clk, int type) { (void)clk; (void)type; clocks = true; return 0; }
static void nandx_disable_clk(int *clk, int type) { (void)clk; (void)type; clocks = false; }
static int nandx_init(void *res) { assert(res && clocks); return 0; }
static void nandx_ioctl(int op, int *arg) { (void)op; assert(arg && clocks); }
static struct mtd_info *mtd_info_create(struct platform_device *p, struct nandx_nfc *n)
{ (void)p; (void)n; return mem_alloc(1, sizeof(struct mtd_info)); }
static void mutex_init(int *lock) { *lock = 0; }
static int scan_bbt(int *info) { (void)info; assert(clocks); return 0; }
static void platform_set_drvdata(struct platform_device *p, void *mtd) { p->data = mtd; }
static int pm_runtime_set_active(struct device *d)
{ (void)d; assert(!enabled && !usage && clocks); if (fault == 1) return -EIO; active = true; return 0; }
static void pm_runtime_get_noresume(struct device *d) { (void)d; usage++; }
static void pm_runtime_set_autosuspend_delay(struct device *d, int ms) { (void)d; assert(ms == 50); }
static void pm_runtime_use_autosuspend(struct device *d) { (void)d; }
static void pm_runtime_enable(struct device *d) { (void)d; assert(active && !enabled); enabled = true; }
static void pm_runtime_disable(struct device *d) { (void)d; assert(enabled); enabled = false; }
static void pm_runtime_set_suspended(struct device *d) { (void)d; assert(!enabled && !usage); active = false; }
static void pm_runtime_mark_last_busy(struct device *d) { (void)d; assert(active && usage); }
static void pm_runtime_put_noidle(struct device *d) { (void)d; assert(usage > 0); usage--; }
static void pm_runtime_put_autosuspend(struct device *d)
{ (void)d; assert(enabled && active && usage > 0); usage--; if (!usage) active = false; }
static int mtd_device_parse_register(struct mtd_info *m, const char *const *types, void *d, void *p, int n)
{
	(void)d; (void)p; assert(m->priv && types == part_types && !n && clocks);
	/* Linux resume_and_get returns -EACCES for disabled/suspended PM. The PMT
	 * parser then returns zero and MTD falls back to a raw master: KR-13. */
	registered = true;
	if (!active || !enabled) return 0;
	assert(usage == 1); usage++; /* checked isbad/read callback */
	pm_runtime_put_autosuspend(NULL);
	assert(active && usage == 1); /* no autosuspend during publication */
	if (fault == 2) return -EIO;
	partitions = 50; return 0;
}
static void mtd_device_unregister(struct mtd_info *m)
{ assert(m && registered && !provider); registered = false; partitions = 0; }
static void get_bbt_goodblocks_num(int *info) { (void)info; assert(active && usage == 1); }
static void debugfs_create_file(const char *name, int mode, void *parent, void *data, void *fops)
{ (void)name; (void)mode; (void)parent; (void)data; assert(fops == &e5_ubi_arm_fops); }
static int sysfs_create_group(int *kobj, void *group)
{ (void)kobj; assert(group == &mtk_nand_attr_group); return fault == 3 ? -ENOMEM : 0; }
static int nandx_ab0_attach(struct platform_device *p, struct mtd_info *m)
{
	(void)p;
	assert(m && active && enabled && usage == 1);
	if (!partitions)
		return -ENODEV;
	if (optional_error)
		return optional_error;
	provider = 1;
	return 0;
}

/* PROBE */

int main(void)
{
	unsigned int cases = 0;
	(void)pm_runtime_get_noresume;
	const int errors[] = {0, -ENODEV, -ENOMEM, -EPERM, -EIO};
	for (fault = 0; fault <= 3; fault++) for (unsigned int i = 0; i < 5; i++) {
		struct platform_device p = {0}; optional_error = errors[i]; warnings = 0;
		int ret = nand_probe(&p);
		if (!fault) {
			assert(!ret && partitions == 50 && registered && enabled && !usage);
			assert(warnings == (optional_error != 0) && provider == !optional_error);
			provider = 0; mtd_device_unregister(p.data); pm_runtime_disable(&p.dev);
			struct mtd_info *m = p.data; struct nandx_nfc *n = m->priv;
			nandx_disable_clk(&n->clk, n->res->nand_type);
			mem_free(n->res); mem_free(n); mem_free(m);
		} else assert(ret < 0 && !registered && !enabled && !usage && !partitions && !warnings);
		assert(!allocations && !clocks); active = false; cases++;
	}
	printf("PASS NANDX_PROBE %u cases; actual probe, modeled PM/PMT/provider boundaries\n", cases);
}
