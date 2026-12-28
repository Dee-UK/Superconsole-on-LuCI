/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_THERMAL_FAILSAFE_FLOOR_H
#define SC_THERMAL_FAILSAFE_FLOOR_H
#ifdef __KERNEL__
#include <linux/types.h>
#else
#include <stdbool.h>
#endif
static inline bool sc_thermal_bindings_complete(unsigned int actual, unsigned int required)
{
	return actual && actual >= required;
}
/* Normal governor aggregation is retained. Only explicitly opted-in cooling
 * devices hold maximum demand when unbound or any bound sensor is invalid. */
static inline unsigned long sc_thermal_fault_floor(unsigned long requested,
		unsigned long maximum, bool enabled, bool has_binding, bool sensor_fault)
{
	if (enabled && (!has_binding || sensor_fault))
		return maximum;
	return requested;
}
#endif
