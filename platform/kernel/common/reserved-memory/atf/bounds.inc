/* SPDX-License-Identifier: GPL-2.0-only */
/* Firmware owns ring contents; Linux admits only spans representable by its ABI. */
static int atf_validate_region(phys_addr_t base, phys_addr_t size)
{
	phys_addr_t end;

	if (!base || (base & (sizeof(u64) - 1)) ||
	    size <= ATF_LOG_CTRL_BUF_SIZE || size > U32_MAX ||
	    check_add_overflow(base, size - 1, &end))
		return -EINVAL;
	return 0;
}

static int atf_validate_ring(phys_addr_t region_size, u64 ring_size)
{
	if (region_size <= ATF_LOG_CTRL_BUF_SIZE || !ring_size ||
	    ring_size > U32_MAX || ring_size > region_size - ATF_LOG_CTRL_BUF_SIZE)
		return -EINVAL;
	return 0;
}

static bool atf_valid_indices(u32 write, u32 read, u32 length)
{
	return length && write < length && read < length;
}
