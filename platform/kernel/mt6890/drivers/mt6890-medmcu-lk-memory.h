/* SPDX-License-Identifier: GPL-2.0 */
/* Selected by MTK_MEDMCU_LK_RESERVED, never a device-name exception.
 * MT6890 uses the LK memory descriptor with the original ten-entry MED layout.
 * This does not select the MT6990 MED_V2 hardware or packet-layout protocol.
 */
#include <linux/unaligned.h>

static int mt6890_medmcu_decode_region(const void *raw, int length,
		phys_addr_t reserved_base, phys_addr_t reserved_size,
		phys_addr_t *base, phys_addr_t *size)
{
	phys_addr_t b, n;

	if (!raw || length != 16)
		return -EINVAL;
	b = get_unaligned_le64(raw);
	n = get_unaligned_le32((const u8 *)raw + 8);
	if (!b || !n || (b & (PAGE_SIZE - 1)) ||
	    b + n < b || b < 0x40000000ULL ||
	    b + n > 0x90000000ULL ||
	    b != reserved_base || n != reserved_size)
		return -EINVAL;
	*base = b;
	*size = n;
	return 0;
}

static int __init mt6890_medmcu_lk_memory(phys_addr_t *base, phys_addr_t *size)
{
	struct device_node *med, *parent, *child;
	const void *raw;
	int length, ret = -EINVAL;

	med = of_find_compatible_node(NULL, NULL, "mediatek,medmcu");
	if (!med)
		return -ENODEV;
	raw = of_get_property(med, "reserve_memory_medmcu_desc", &length);
	parent = of_find_node_by_path("/reserved-memory");
	if (raw && parent) {
		for_each_child_of_node(parent, child) {
			struct reserved_mem *r = of_reserved_mem_lookup(child);
			if (r && !mt6890_medmcu_decode_region(raw, length, r->base,
					r->size, base, size)) {
				ret = 0;
				of_node_put(child);
				break;
			}
		}
	}
	of_node_put(parent);
	of_node_put(med);
	return ret;
}
