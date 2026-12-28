/* SPDX-License-Identifier: GPL-2.0-only */
int sspm_reserve_memory_init(void)
{
	phys_addr_t base, size, total = 0, offset = 0;
	void __iomem *mapping;
	unsigned int id;
	int ret;

	if (sspm_mem_base_virt)
		return 0;
	if (!NUMS_MEM_ID || !sspm_pdev)
		return -EINVAL;
	ret = sspm_shared_memory_region(sspm_pdev->dev.of_node, &base, &size);
	if (ret) {
		dev_err(&sspm_pdev->dev, "invalid SSPM shared reserved memory: %d\n", ret);
		return ret;
	}
	/* Check the actual compiled layout BEFORE mapping or publishing addresses. */
	for (id = 0; id < NUMS_MEM_ID; id++) {
		if (sspm_reserve_mblock[id].size > (phys_addr_t)~0 ||
		    check_add_overflow(total, (phys_addr_t)sspm_reserve_mblock[id].size, &total))
			return -EOVERFLOW;
	}
	if (total > size) {
		dev_err(&sspm_pdev->dev, "SSPM layout needs %pa bytes, reserved %pa\n", &total, &size);
		return -ENOSPC;
	}
	mapping = ioremap_wc(base, size);
	if (!mapping)
		return -ENOMEM;
	sspm_mem_base_phys = base;
	sspm_mem_size = size;
	sspm_mem_base_virt = (phys_addr_t)(uintptr_t)mapping;
	for (id = 0; id < NUMS_MEM_ID; id++) {
		sspm_reserve_mblock[id].start_phys = base + offset;
		sspm_reserve_mblock[id].start_virt = sspm_mem_base_virt + offset;
		offset += sspm_reserve_mblock[id].size;
	}
	dev_info(&sspm_pdev->dev, "SSPM shared memory: base=%pa size=%pa used=%pa\n", &base, &size, &total);
	return 0;
}
