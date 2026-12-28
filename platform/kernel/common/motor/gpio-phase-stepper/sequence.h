/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_GPIO_STEPPER_SEQUENCE_H
#define SC_GPIO_STEPPER_SEQUENCE_H

#include "stepper-api.h"

static inline unsigned int sc_stepper_phase(unsigned int previous, int reverse)
{
	return (previous + (reverse ? 7 : 1)) & 7;
}

static inline unsigned int sc_stepper_mask(unsigned int phase)
{
	/* GPIO descriptor order is winding A, B, C, D. */
	static const unsigned char half_steps[] = { 1, 3, 2, 6, 4, 12, 8, 9 };

	return half_steps[phase & 7];
}

static inline int sc_stepper_limits_valid(const struct sc_stepper_info *l)
{
	return l->max_steps && l->max_steps <= 65536 &&
		l->min_interval_us && l->min_interval_us <= l->max_interval_us &&
		l->max_interval_us <= 1000000 && l->max_duration_ms &&
		l->max_duration_ms <= 300000;
}

static inline int sc_stepper_request_valid(const struct sc_stepper_move *m,
					 const struct sc_stepper_info *l)
{
	/* Promote before negating: even INT_MIN is rejected without overflow. */
	__u64 steps = m->steps < 0 ? -(__s64)m->steps : m->steps;

	return sc_stepper_limits_valid(l) &&
		m->version == SC_STEPPER_API_VERSION && !m->flags && steps &&
		steps <= l->max_steps && m->interval_us >= l->min_interval_us &&
		m->interval_us <= l->max_interval_us &&
		steps * m->interval_us <= (__u64)l->max_duration_ms * 1000;
}

#endif
