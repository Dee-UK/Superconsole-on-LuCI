/* SPDX-License-Identifier: GPL-2.0-only */
/* Validate the entire fixed layout before publishing any block or mapping it. */
static int mcupm_validate_memory_layout(phys_addr_t base, phys_addr_t size)
{
	phys_addr_t used = 0, end;
	unsigned int id;

	if (!base || !size || check_add_overflow(base, size - 1, &end))
		return -EINVAL;
	for (id = 0; id < NUMS_MCUPM_MEM_ID; id++) {
		if (check_add_overflow(base, used, &end) ||
		    check_add_overflow(used, mcupm_reserve_mblock[id].size, &used) ||
		    used > size)
			return -EINVAL;
	}
	return 0;
}
