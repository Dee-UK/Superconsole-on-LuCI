/* SPDX-License-Identifier: GPL-2.0-only */
/* Exact stock helper, synthetic disjoint tuples; no packet/conntrack lifetime. */
#include <stdint.h>
#include <stddef.h>
#include "tuple-layout.h"
extern _Bool retained_invert_tuple(void *, const void *);
struct guarded { unsigned char before[32], data[40], after[32]; };
static struct guarded original, saved, inverse, restored;
static void out(const char *s) { volatile uint32_t *uart=(void *)0x9000000; while (*s) *uart=(unsigned char)*s++; }
static void finish(int bad)
{
	out(bad ? "TUPLE_FAIL\n" : "TUPLE_ALL_PASS\n");
	register uint64_t x0 __asm__("x0")=0x84000008;
	__asm__ volatile("hvc #0" :: "r"(x0) : "memory");
	for (;;) __asm__ volatile("wfe");
}
static void check(int ok) { if (!ok) finish(1); }
void fixture_exception(uint64_t esr, uint64_t elr, uint64_t far)
{ (void)esr; (void)elr; (void)far; out("TUPLE_EXCEPTION\n"); finish(1); }
static void copy(void *to, const void *from, size_t bytes)
{ unsigned char *a=to; const unsigned char *b=from; while (bytes--) *a++=*b++; }
static void same(const void *a, const void *b, size_t bytes)
{ const unsigned char *x=a,*y=b; while (bytes--) check(*x++==*y++); }
static void reset(struct guarded *g, unsigned int value)
{ unsigned char *p=(void *)g; for (size_t i=0;i<sizeof(*g);i++) p[i]=(unsigned char)value; }
static void guards(struct guarded *g, unsigned int value)
{ for (size_t i=0;i<32;i++) check(g->before[i]==value && g->after[i]==value); }
static void expected(unsigned char *to, const unsigned char *from)
{
	for (size_t i=0;i<TUPLE_BYTES;i++) to[i]=0;
	copy(to,from+DST_ADDR,4); copy(to+DST_ADDR,from,4);
	copy(to+SRC_PORT,from+DST_PORT,2); copy(to+DST_PORT,from+SRC_PORT,2);
	copy(to+L3NUM,from+L3NUM,2); to[PROTOCOL]=6; to[DIRECTION]=!from[DIRECTION];
}
void fixture_main(void)
{
	check(TUPLE_BYTES==sizeof(original.data) && DST_ADDR+4<=TUPLE_BYTES && DIRECTION<TUPLE_BYTES);
	const unsigned int ports[]={0,1,255,256,1023,32768,65534,65535};
	unsigned int cases=0;
	for (unsigned int address=0;address<16;address++)
		for (unsigned int source=0;source<8;source++)
			for (unsigned int destination=0;destination<8;destination++)
				for (unsigned int direction=0;direction<2;direction++) {
					reset(&original,0xa5); reset(&inverse,0x5a); reset(&restored,0x3c);
					/* Nonzero unused bytes distinguish complete clearing from a partial copy. */
					for (size_t i=0;i<4;i++) {
						original.data[i]=(unsigned char)(address*17+i*53);
						original.data[DST_ADDR+i]=(unsigned char)(255-address*11-i*37);
					}
					/* Ports are network-order bytes; never compare host-endian numeric values. */
					original.data[SRC_PORT]=(unsigned char)(ports[source]>>8);
					original.data[SRC_PORT+1]=(unsigned char)ports[source];
					original.data[DST_PORT]=(unsigned char)(ports[destination]>>8);
					original.data[DST_PORT+1]=(unsigned char)ports[destination];
					original.data[L3NUM]=2; original.data[L3NUM+1]=0;
					original.data[PROTOCOL]=6; original.data[DIRECTION]=(unsigned char)direction;
					copy(&saved,&original,sizeof(saved));
					unsigned char wanted[40], roundtrip[40]; expected(wanted,original.data); expected(roundtrip,wanted);
					check(retained_invert_tuple(inverse.data,original.data));
					same(inverse.data,wanted,TUPLE_BYTES); same(&original,&saved,sizeof(saved)); guards(&inverse,0x5a);
					check(retained_invert_tuple(restored.data,inverse.data));
					same(restored.data,roundtrip,TUPLE_BYTES); same(inverse.data,wanted,TUPLE_BYTES); guards(&restored,0x3c);
					cases++;
				}
	check(cases==2048); out("RETAINED_IPV4_TCP_TUPLE_2048_PASS\n"); finish(0);
}
