/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_AB0_NANDX_SCOPE_H
#define SC_AB0_NANDX_SCOPE_H
#include "lk-ab0.h"
#ifdef __KERNEL__
#include <linux/types.h>
#else
#include <stdbool.h>
#include <stdint.h>
typedef uint64_t u64;
typedef uint32_t u32;
typedef uint8_t u8;
#endif

enum nandx_ab0_operation { NANDX_AB0_NONE, NANDX_AB0_ERASE, NANDX_AB0_PROGRAM };
#ifdef CONFIG_SC_LK_AB0_NANDX
/* Private built-in API. All calls hold the NAND device mutex and power. No
 * exported symbol, userspace arm, MTD flag change or arbitrary-payload writer.
 * The backend validates actual partition/master/extent and the common planner
 * supplies the immutable target. Scope is revoked before releasing the mutex.
 */
int nandx_ab0_begin(u64 base, const struct sc_ab0_geometry *geometry,
		   const sc_ab0_byte target[SC_AB0_RECORD_BYTES]);
int nandx_ab0_arm(unsigned int bank, enum nandx_ab0_operation operation);
void nandx_ab0_idle(void);
int nandx_ab0_end(void);
bool nandx_ab0_session(void);
bool nandx_ab0_allows(u64 offset, size_t bytes, bool erase,
		    const u8 *data, const u8 *oob);
#else
static inline bool nandx_ab0_session(void) { return false; }
static inline bool nandx_ab0_allows(u64 offset, size_t bytes, bool erase,
				  const u8 *data, const u8 *oob)
{ (void)offset; (void)bytes; (void)erase; (void)data; (void)oob; return false; }
#endif
#endif
