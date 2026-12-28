/* SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note */
#ifndef SC_GPIO_STEPPER_API_H
#define SC_GPIO_STEPPER_API_H

#include <linux/ioctl.h>
#include <linux/types.h>

#define SC_STEPPER_API_VERSION 1

/* Relative electrical half-steps, never an absolute angle or position. */
struct sc_stepper_move {
	__u32 version;
	__s32 steps;
	__u32 interval_us;
	__u32 flags; /* Must be zero. */
};

struct sc_stepper_info {
	__u32 version;
	__u32 max_steps;
	__u32 min_interval_us;
	__u32 max_interval_us;
	__u32 max_duration_ms;
	__u32 running;
	__s32 completed_steps; /* Last/current request only; not shaft position. */
	__u32 reserved;
};

/* MOVE is synchronous and interruptible. STOP may be issued on the same fd
 * from another thread. Interrupted/cancelled moves never restart implicitly.
 */
#define SC_STEPPER_MOVE _IOW('M', 0x80, struct sc_stepper_move)
#define SC_STEPPER_STOP _IO('M', 0x81)
#define SC_STEPPER_GET_INFO _IOR('M', 0x82, struct sc_stepper_info)

#endif
