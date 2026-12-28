/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint32_t __le32;
typedef uint64_t phys_addr_t;
#define __iomem
#define __packed __attribute__((packed))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define IS_ERR_OR_NULL(p) (!(p) || (uintptr_t)(p) >= (uintptr_t)-4095)
#define le32_to_cpu(v) (v)
struct firmware { size_t size; const u8 *data; };
struct mtk_wed_wo { unsigned int unused; };
@@TYPES@@
static struct mtk_wed_wo_memory_region mem_region[4];
static unsigned int copies, cases;
static u8 destination[4][128];
static void memcpy_toio(void *dst,const void *src,size_t n)
{ copies++; memcpy(dst,src,n); }
@@PARSER@@
static void reset(void)
{
 unsigned int i;
 copies=0;memset(destination,0,sizeof(destination));memset(mem_region,0,sizeof(mem_region));
 for(i=0;i<4;i++){mem_region[i].phy_addr=0x1000+i*0x100;mem_region[i].addr=destination[i];mem_region[i].size=sizeof(destination[i]);}
}
static struct firmware image(size_t payload,unsigned int count)
{
 struct firmware fw={.size=payload+count*sizeof(struct mtk_wed_fw_region)+sizeof(struct mtk_wed_fw_trailer)};
 u8 *data=calloc(1,fw.size);assert(data);fw.data=data;
 data[fw.size-sizeof(struct mtk_wed_fw_trailer)+offsetof(struct mtk_wed_fw_trailer,num_region)]=count;
 for(unsigned int i=0;i<count;i++){
  struct mtk_wed_fw_region *r=(void *)(data+payload+i*sizeof(*r));r->addr=0x1000+(i%4)*0x100;r->len=1;
 }
 memset(data,0x5a,payload);return fw;
}
static int run(struct firmware *fw)
{ cases++;return mtk_wed_mcu_run_firmware(NULL,fw); }
static void unchanged(void)
{ assert(!copies);for(unsigned int i=0;i<4;i++){assert(!mem_region[i].consumed);for(unsigned int n=0;n<sizeof(destination[i]);n++)assert(!destination[i][n]);} }
int main(void)
{
 reset();assert(run(NULL)==-EINVAL);unchanged();
 struct firmware absent={.size=100,.data=NULL};assert(run(&absent)==-EINVAL);
 for(size_t n=0;n<sizeof(struct mtk_wed_fw_trailer);n++){
  struct firmware fw={.size=n,.data=calloc(1,n?n:1)};reset();assert(run(&fw)==-EINVAL);unchanged();free((void *)fw.data);
 }
 for(unsigned int count=0;count<256;count++){
  struct firmware fw=image(0,0);((u8 *)fw.data)[offsetof(struct mtk_wed_fw_trailer,num_region)]=count;
  reset();assert(run(&fw)==-EINVAL);unchanged();free((void *)fw.data);
 }
 for(size_t payload=1;payload<130;payload++)for(unsigned int count=1;count<=4;count++){
  struct firmware fw=image(payload,count);reset();int result=run(&fw);
  if(count>payload){assert(result==-EINVAL);unchanged();}else{assert(!result && copies==count);for(unsigned int i=0;i<count;i++)assert(destination[i][0]==0x5a);}
  free((void *)fw.data);
 }
 for(unsigned int which=0;which<2;which++)for(unsigned int fault=0;fault<5;fault++){
  struct firmware fw=image(16,2);struct mtk_wed_fw_region *r=(void *)(fw.data+16+which*sizeof(*r));reset();
  switch(fault){case 0:r->len=UINT32_MAX;break;case 1:r->addr=0x9999;break;case 2:mem_region[which].addr=NULL;break;case 3:mem_region[which].addr=(void *)(uintptr_t)-ENOMEM;break;case 4:mem_region[which].size=0;break;}
  assert(run(&fw)<0);unchanged();free((void *)fw.data);
 }
 struct firmware fw=image(16,2);reset();mem_region[0].shared=true;mem_region[0].consumed=true;assert(!run(&fw)&&copies==1&&destination[0][0]==0&&destination[1][0]==0x5a);free((void *)fw.data);
 fw=image(16,2);reset();((struct mtk_wed_fw_region *)(fw.data+16))->len=16;assert(run(&fw)==-EINVAL);unchanged();free((void *)fw.data);
 printf("PASS %u actual WED parser cases; short/truncated metadata, unaligned offsets, cumulative lengths, absent/error mappings, no partial MMIO, shared regions\n",cases);
}
