/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef SC_NFT_NAT_BRIDGE_H
#define SC_NFT_NAT_BRIDGE_H
#ifdef __KERNEL__
#ifndef SC_NAT_REFERENCE_LINUX
#error "Target kernel admission is incomplete; reference qualification only"
#endif
#include <linux/types.h>
typedef u8 nb_u8;typedef u32 nb_u32;typedef s32 nb_s32;
#else
#include <stdint.h>
typedef uint8_t nb_u8;typedef uint32_t nb_u32;typedef int32_t nb_s32;
#endif
/* Our boundary records, not replacement Linux headers. Callback state is opaque.
 * Stock family APIs need a qualified kernel binding before target use.
 */
typedef unsigned int (*nb_hookfn)(void*,void*,const void*);
struct nb_source_hook {
 nb_hookfn hook;void *dev,*priv;nb_u8 pf,type,pad[2];nb_u32 hooknum;nb_s32 priority;
};
struct nb_stock_hook {
 nb_hookfn hook;void *dev,*priv;nb_u8 pf,pad[3];nb_u32 hooknum;nb_s32 priority;
};
enum nb_phase {NB_FREE,NB_STARTING,NB_ACTIVE,NB_RETIRING};
struct nb_slot {
 const void *key;void *net;
 struct nb_stock_hook v6,v4;
 enum nb_phase phase;
};
#define NB_CAPACITY 8
struct nb_backend {
 void *opaque;
 void (*lock)(void*);void (*unlock)(void*);
 int (*reg)(void*,void*,const struct nb_stock_hook*);
 void (*unreg)(void*,void*,const struct nb_stock_hook*);
 /* Must block until all possible readers of removed records have finished. */
 void (*synchronize)(void*);
};
struct nb_bridge {struct nb_backend backend;struct nb_slot slots[NB_CAPACITY];unsigned int ready,dying;};
/* init requires a zero-initialized object; no reinit while owned records exist.
 * Backend must not re-enter bridge operations under its nonrecursive lock.
 * Caller retains namespace and callback code/private data through retirement.
 * The source is immutable for the duration of register; afterwards it may be
 * changed or destroyed. Its address is only an identity key until unregister.
 */
int nb_init(struct nb_bridge*,const struct nb_backend*);
int nb_register_key(struct nb_bridge*,void*,const void*,const struct nb_source_hook*);
int nb_register(struct nb_bridge*,void*,const struct nb_source_hook*);
int nb_unregister(struct nb_bridge*,void*,const void*);
int nb_shutdown(struct nb_bridge*);
#endif
