/* SPDX-License-Identifier: GPL-2.0-only */
/* Resolve Linux shared memory, never the distinct LK SSPM firmware reservation. */
static int sspm_shared_memory_region(struct device_node *np,
				     phys_addr_t *base, phys_addr_t *size)
{
	struct device_node *node, *selected = NULL;
	struct reserved_mem *rmem;
	u32 legacy_base, legacy_size;
	phys_addr_t end;
	bool has_base, has_size;
	int len;

	if (of_find_property(np, "memory-region", NULL)) {
		if (!of_get_property(np, "memory-region", &len) || len != sizeof(__be32))
			return -EINVAL;
		selected = of_parse_phandle(np, "memory-region", 0);
		if (!selected)
			return -EINVAL;
		if (!of_device_is_available(selected) ||
		    !of_device_is_compatible(selected, SSPM_MEM_RESERVED_KEY)) {
			of_node_put(selected);
			return -EINVAL;
		}
	} else {
		/* Retain the established binding, but never choose an ambiguous node. */
		for_each_compatible_node(node, NULL, SSPM_MEM_RESERVED_KEY) {
			if (!of_device_is_available(node))
				continue;
			if (selected) {
				of_node_put(selected);
				of_node_put(node);
				return -EINVAL;
			}
			selected = of_node_get(node);
		}
	}
	if (!selected)
		return -ENODEV;
	rmem = of_reserved_mem_lookup(selected);
	of_node_put(selected);
	if (!rmem)
		return -ENODEV;
	if (!rmem->base || !rmem->size ||
	    check_add_overflow(rmem->base, rmem->size - 1, &end))
		return -EINVAL;

	/* Legacy u32 overrides must be complete and agree with reserved-memory. */
	has_base = of_find_property(np, "sspm_res_ram_start", NULL) != NULL;
	has_size = of_find_property(np, "sspm_res_ram_size", NULL) != NULL;
	if (has_base != has_size)
		return -EINVAL;
	if (has_base) {
		if (!of_get_property(np, "sspm_res_ram_start", &len) || len != sizeof(__be32) ||
		    of_property_read_u32(np, "sspm_res_ram_start", &legacy_base) ||
		    !of_get_property(np, "sspm_res_ram_size", &len) || len != sizeof(__be32) ||
		    of_property_read_u32(np, "sspm_res_ram_size", &legacy_size))
			return -EINVAL;
		if (legacy_base != rmem->base || legacy_size != rmem->size)
			return -EINVAL;
	}
	*base = rmem->base;
	*size = rmem->size;
	return 0;
}
