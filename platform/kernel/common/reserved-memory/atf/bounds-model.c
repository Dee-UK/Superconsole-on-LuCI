/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
typedef uint64_t phys_addr_t;
typedef uint64_t u64;
typedef uint32_t u32;
#define U32_MAX UINT32_MAX
#define ATF_LOG_CTRL_BUF_SIZE 512
#define check_add_overflow(a,b,d) __builtin_add_overflow((a),(b),(d))
@@BOUNDS@@
int main(void)
{
 const uint64_t v[]={0,1,7,8,511,512,513,1024,UINT32_MAX,UINT64_MAX-7,UINT64_MAX};unsigned n=0;
 for(unsigned b=0;b<11;b++)for(unsigned s=0;s<11;s++) {
  bool valid=v[b] && !(v[b]&7) && v[s]>512 && v[s]<=UINT32_MAX && (__uint128_t)v[b]+v[s]-1<=UINT64_MAX;
  assert((atf_validate_region(v[b],v[s])==0)==valid);n++;
  for(unsigned r=0;r<11;r++) {
   valid=v[s]>512 && v[r] && v[r]<=UINT32_MAX && v[r]<=v[s]-512;
   assert((atf_validate_ring(v[s],v[r])==0)==valid);n++;
  }
 }
 for(unsigned w=0;w<11;w++)for(unsigned r=0;r<11;r++)for(unsigned l=0;l<11;l++) {
  u32 a=v[w],b=v[r],c=v[l];
  assert(atf_valid_indices(a,b,c)==(c && a<c && b<c));n++;
 }
 printf("PASS %u actual ATF region/header/offset boundary cases against independent oracle\n",n);
}
