/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdint.h>
typedef uint64_t phys_addr_t;
#define NUMS_MCUPM_MEM_ID 3
#define check_add_overflow(a,b,d) __builtin_add_overflow((a),(b),(d))
struct {phys_addr_t size;} mcupm_reserve_mblock[NUMS_MCUPM_MEM_ID];
@@LAYOUT@@
static int reference(uint64_t base,uint64_t size) {
 __uint128_t used=0;
 if(!base||!size||(__uint128_t)base+size-1>UINT64_MAX)return -EINVAL;
 for(unsigned i=0;i<NUMS_MCUPM_MEM_ID;i++) {
  if((__uint128_t)base+used>UINT64_MAX)return -EINVAL;
  used+=mcupm_reserve_mblock[i].size;
  if(used>size)return -EINVAL;
 }
 return 0;
}
int main(void) {
 const uint64_t values[]={0,1,2,63,64,127,128,UINT64_MAX/2,UINT64_MAX-1,UINT64_MAX};unsigned count=0;
 for(unsigned b=0;b<10;b++)for(unsigned s=0;s<10;s++)
 for(unsigned x=0;x<10;x++)for(unsigned y=0;y<10;y++)for(unsigned z=0;z<10;z++) {
  mcupm_reserve_mblock[0].size=values[x];mcupm_reserve_mblock[1].size=values[y];mcupm_reserve_mblock[2].size=values[z];
  assert(mcupm_validate_memory_layout(values[b],values[s])==reference(values[b],values[s]));count++;
 }
 printf("PASS %u actual MCUPM layout boundary cases against 128-bit oracle\n",count);
}
