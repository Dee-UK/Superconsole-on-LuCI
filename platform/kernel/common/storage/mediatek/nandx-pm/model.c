/* SPDX-License-Identifier: GPL-2.0-only */
/* Runtime PM, locking and controller operations are explicit test boundaries. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
typedef long long loff_t;
typedef uint8_t u8;
struct device { struct device *parent; };
struct nandx_nfc { int lock; };
struct mtd_info { void *priv; struct device dev; unsigned int bitflip_threshold, writesize; };
static struct device dev;
static struct nandx_nfc nfc;
static struct mtd_info mtd = { &nfc, { &dev }, 8, 4096 };
static int pm_result, io_result, usage, locked, io_calls, warnings, releases;
static unsigned int cases;
u8 *nandx_read_buffer, *nandx_write_buffer;
static u8 storage[2][8192];
static int allocation_failure, allocation_calls, allocation_direction;
#define GFP_NOIO 0
void *kmalloc(size_t bytes, int flags)
{
	assert(bytes == 8192 && flags == GFP_NOIO && usage == 1 && locked == 1);
	allocation_calls++; return allocation_failure ? NULL : storage[allocation_direction];
}
int pm_runtime_resume_and_get(struct device *p)
{ assert(p == &dev); if (pm_result >= 0) usage++; return pm_result; }
void pm_runtime_get_sync(struct device *p) { assert(p == &dev); usage++; }
void mutex_lock(int *p) { assert(p == &nfc.lock && !locked && usage == 1); locked++; }
static void nandx_release_device(struct mtd_info *p)
{ assert(p == &mtd && locked == 1 && usage == 1); locked--; usage--; releases++; }
static int nand_operation(struct mtd_info *p, loff_t from, size_t len,
                          size_t *retlen, uint8_t *buf, void *oob, bool read)
{
	(void)read; assert(p == &mtd && !from && len == 8 && buf && !oob && locked && usage);
	io_calls++; *retlen = io_result < 0 ? 0 : len; return io_result;
}
static int nandx_sync(void) { assert(locked && usage); io_calls++; return io_result; }
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define dev_err(...) (warnings++)
#ifdef FULL_OOB_SOURCE
/* Only queue publication/allocation are modeled here; no media operation. */
struct list_head { int unused; };
struct oob_page { loff_t page; struct list_head node; };
struct mtd_oob_ops { u8 *datbuf, *oobbuf; size_t len, ooblen, retlen, oobretlen; unsigned int ooboffs; };
static struct oob_page queue_page;
static bool queue_present;
static int queue_failure, queue_allocations;
#define OOB_SIZE 64
static u8 oob_buf[OOB_SIZE];
#define list_for_each_entry(pos, head, member) \
	for ((pos) = queue_present ? &queue_page : NULL; (pos); (pos) = NULL)
#define list_for_each_entry_safe(pos, n, head, member) \
	for ((pos) = queue_present ? &queue_page : NULL, (n) = NULL; (pos); (pos) = (n))
static void list_del_init(struct list_head *node) { (void)node; assert(0); }
#define list_add_tail(entry, head) do { assert((entry) == &queue_page.node); queue_present = true; } while (0)
static void *mem_alloc(size_t count, size_t bytes)
{
	assert(count == 1 && bytes == sizeof(queue_page) && locked && usage);
	queue_allocations++; return queue_failure ? NULL : &queue_page;
}
static void mem_free(void *p) { (void)p; assert(0); }
static void nand_copy_to_oob(struct mtd_info *p, u8 *dst, u8 *src, u8 len)
{ (void)p; (void)dst; (void)src; (void)len; assert(0); }
#define BUG() assert(0)
#endif
/* NATIVE */
int main(void)
{
	const int power[] = {-5, -13, -110, 0, 1};
	const int errors[] = {-74, 0, 2};
	for (unsigned int p = 0; p < 5; p++)
		for (unsigned int e = 0; e < 3; e++)
			for (unsigned int operation = 0; operation < 3; operation++) {
				uint8_t data[8] = {0}; size_t length = 99; int ret = 0;
				pm_result = power[p]; io_result = errors[e];
				usage = locked = io_calls = warnings = releases = 0;
				if (!operation) ret = nand_read(&mtd, 0, 8, &length, data);
				else if (operation == 1) ret = nand_write(&mtd, 0, 8, &length, data);
				else nand_sync(&mtd);
				assert(!usage && !locked);
				if (pm_result < 0) {
					assert(!io_calls && !releases);
					if (operation < 2) assert(ret == pm_result && length == 0);
					else assert(warnings == 1);
				} else {
					assert(io_calls == 1 && releases == 1);
					if (operation < 2) assert(ret == io_result && length == (io_result < 0 ? 0 : 8));
					else assert(warnings == (io_result != 0));
				}
				cases++;
			}
#ifndef ORIGINAL_SOURCE
	for (unsigned int power = 0; power < 3; power++)
		for (unsigned int write = 0; write < 2; write++)
			for (unsigned int present = 0; present < 2; present++)
				for (unsigned int failure = 0; failure < 2; failure++) {
					pm_result = power == 0 ? -110 : power == 1 ? 0 : 1;
					usage = locked = releases = allocation_calls = 0;
					allocation_failure = failure; allocation_direction = write;
					nandx_read_buffer = nandx_write_buffer = NULL;
					u8 **target = write ? &nandx_write_buffer : &nandx_read_buffer;
					if (present) *target = storage[write];
					int ret = nandx_get_oob_device(&mtd, write);
					if (pm_result < 0) assert(ret == pm_result && !usage && !locked && !releases && !allocation_calls);
					else if (!present && failure) assert(ret == -ENOMEM && !usage && !locked && releases == 1 && !*target);
					else {
						assert(!ret && locked && usage && !releases && *target == storage[write]);
						assert(allocation_calls == !present); nandx_release_device(&mtd);
					}
					assert(!usage && !locked); cases++;
				}
#endif
#ifdef FULL_OOB_SOURCE
	for (unsigned int power = 0; power < 3; power++)
		for (unsigned int cached = 0; cached < 2; cached++)
			for (unsigned int buffer_fail = 0; buffer_fail < 2; buffer_fail++)
				for (unsigned int queued = 0; queued < 2; queued++)
					for (unsigned int queue_fail = 0; queue_fail < 2; queue_fail++) {
						u8 payload[2] = {0};
						struct mtd_oob_ops ops = { .oobbuf = payload, .ooblen = 2, .retlen = 99, .oobretlen = 99 };
						pm_result = power == 0 ? -110 : power == 1 ? 0 : 1;
						usage = locked = releases = allocation_calls = io_calls = queue_allocations = 0;
						allocation_direction = 1; allocation_failure = buffer_fail;
						nandx_write_buffer = cached ? storage[1] : NULL;
						queue_present = queued; queue_page.page = 0; queue_failure = queue_fail;
						int ret = nand_write_oob(&mtd, 0, &ops);
						assert(!usage && !locked && !io_calls && ops.retlen == 0);
						if (pm_result < 0) assert(ret == pm_result && !releases && !allocation_calls && !queue_allocations && !ops.oobretlen);
						else if ((!cached && buffer_fail) || (!queued && queue_fail))
							assert(ret == -ENOMEM && releases == 1 && !ops.oobretlen && queue_present == (bool)queued);
						else assert(!ret && releases == 1 && ops.oobretlen == 2 && queue_present);
						cases++;
					}
	assert(cases == 117);
#elif defined(ORIGINAL_SOURCE)
	assert(cases == 45);
#else
	assert(cases == 69);
#endif
	printf("PASS %u actual NAND PM/IO/buffer cases; modeled PM and IO only\n", cases);
}
