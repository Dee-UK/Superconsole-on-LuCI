/* Execute native provider/core/consumer functions; DT, regmap and allocation
 * boundaries are simulated. No physical calibration or device access. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint16_t u16;
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define EFUSE_REG_WIDTH 2
#define RG_OTP_RD_TRIG 0
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) ((~0U<<(l))&(~0U>>(31-(h))))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define ERR_CAST(p) ((void *)(p))
#define dev_err(...) ((void)0)
#define dev_info(...) ((void)0)
struct device_node { const char *name; struct device_node *parent; };
struct device { struct device *parent; struct device_node *of_node; void *data; };
struct platform_device { struct device dev; };
struct of_phandle_args { struct device_node *np; int args_count; unsigned args[1]; };
struct efuse_chip_data { unsigned base,regtbl[1],reg_num; };
struct mt6397_chip { void *regmap; };
struct mt635x_efuse { void *regmap; const struct efuse_chip_data *data; unsigned trig_sta; int lock; struct device *dev; };
struct nvmem_config { int stride,word_size; bool read_only,add_legacy_fixed_of_cells; const char *name; unsigned size; int (*reg_read)(void *,unsigned,void *,size_t); void *priv; struct device *dev; };
struct nvmem_device { struct device dev; void *layout; };
struct nvmem_cell_entry { unsigned offset,bytes; };
struct nvmem_cell { struct nvmem_cell_entry *entry; };
static struct device_node provider={"pmic_efuse",NULL}, cellnode={"t_e_data1@6c",&provider}, consumer={"pmic_temp",NULL};
static struct nvmem_device registered;
static struct nvmem_cell_entry entry;
static struct nvmem_config seen;
static const struct efuse_chip_data chipdata={.base=0x100,.regtbl={2},.reg_num=128};
static int provider_ready,cell_ready,reg_error,read_error,short_read,wrong_name,dt_error,cell_get_count,cell_put_count,refs;
static unsigned read_offset,read_bytes;
static u16 calibration[6]={0x6100,0x359b,0x1207,0x2408,0x5609,0x000a};
static void *dev_get_drvdata(struct device *d){return d->data;}
static void *devm_kzalloc(struct device *d,size_t n,int f){(void)d;(void)f;return calloc(1,n);}
static void *devm_kcalloc(struct device *d,size_t n,size_t s,int f){(void)d;(void)f;return calloc(n,s);}
static void kfree(void *p){free(p);}
static const void *of_device_get_match_data(struct device *d){(void)d;return &chipdata;}
static int regmap_read(void *m,unsigned addr,unsigned *v){assert(m&&addr==0x102);*v=0;return reg_error;}
static void mutex_init(int *m){*m=1;}
static void mutex_destroy(int *m){*m=0;}
static void platform_set_drvdata(struct platform_device *p,void *v){p->dev.data=v;}
static int mt635x_efuse_read(void *p,unsigned o,void *v,size_t n){assert(p&&o==0x6c&&n==12);read_offset=o;read_bytes=n;if(read_error)return read_error;memcpy(v,calibration,n);return 0;}
static int nvmem_add_cells_from_dt(struct nvmem_device *n,struct device_node *np){assert(n==&registered&&np==&provider);if(dt_error)return dt_error;entry=(struct nvmem_cell_entry){0x6c,12};cell_ready=1;return 0;}
static int of_property_match_string(struct device_node *n,const char *prop,const char *id){assert(n==&consumer&&!strcmp(prop,"nvmem-cell-names"));return wrong_name||strcmp(id,cellnode.name)?-EINVAL:0;}
static int of_parse_phandle_with_optional_args(struct device_node *n,const char *p,const char *a,int index,struct of_phandle_args *s){assert(n==&consumer&&!strcmp(p,"nvmem-cells")&&!strcmp(a,"#nvmem-cell-cells"));if(index<0)return -EINVAL;s->np=&cellnode;s->args_count=0;return 0;}
static struct device_node *of_get_parent(struct device_node *n){return n->parent;}
static struct device_node *of_get_next_parent(struct device_node *n){return n->parent;}
static int of_node_name_eq(struct device_node *n,const char *name){return !strcmp(n->name,name);}
static void of_node_put(struct device_node *n){(void)n;}
static int device_match_of_node;
static struct nvmem_device *__nvmem_device_get(struct device_node *n,int match){(void)match;assert(n==&provider);if(!provider_ready)return ERR_PTR(-EPROBE_DEFER);refs++;return &registered;}
static void __nvmem_device_put(struct nvmem_device *n){assert(n==&registered);refs--;}
static int nvmem_layout_module_get_optional(struct nvmem_device *n){assert(n==&registered);return 0;}
static void nvmem_layout_module_put(struct nvmem_device *n){assert(n==&registered);}
static struct nvmem_cell_entry *nvmem_find_cell_entry_by_node(struct nvmem_device *n,struct device_node *c){assert(n==&registered&&c==&cellnode);return cell_ready?&entry:NULL;}
static struct nvmem_cell *nvmem_create_cell(struct nvmem_cell_entry *e,const char *id,int index){assert(!strcmp(id,cellnode.name)&&index==0);struct nvmem_cell *c=malloc(sizeof(*c));c->entry=e;cell_get_count++;return c;}
static struct nvmem_cell *nvmem_cell_get_from_lookup(struct device *d,const char *id){(void)d;(void)id;return ERR_PTR(-ENOENT);}
static void nvmem_cell_put(struct nvmem_cell *c){assert(c&&!IS_ERR(c));cell_put_count++;refs--;free(c);}
static void *nvmem_cell_read(struct nvmem_cell *c,size_t *len){assert(c->entry==&entry);*len=short_read?10:entry.bytes;void *b=malloc(entry.bytes);int r=seen.reg_read(seen.priv,entry.offset,b,entry.bytes);if(r){free(b);return ERR_PTR(r);}return b;}
static struct nvmem_device *devm_nvmem_register(struct device *dev,const struct nvmem_config *config);
/* ACTUAL_FUNCTIONS */
static struct nvmem_device *devm_nvmem_register(struct device *dev,const struct nvmem_config *config){
 seen=*config;registered.dev.of_node=dev->of_node;int rval=0;struct nvmem_device *nvmem=&registered;
 /* ACTUAL_REGISTRATION_BLOCK */
 provider_ready=1;return &registered;
err_remove_cells: cell_ready=0;return ERR_PTR(rval);
}
static void reset(void){provider_ready=cell_ready=reg_error=read_error=short_read=wrong_name=dt_error=cell_get_count=cell_put_count=refs=0;read_offset=read_bytes=0;registered.layout=NULL;memset(&seen,0,sizeof(seen));}
static int probe(struct platform_device *p){int r=mt635x_efuse_probe(p);return r;}
static int consume(struct device *d,struct pmic_efuse_data *e){struct pmic_cali_data c={.iio_chan_id=0};return mt6330_read_efuse(d,e,&c);}
int main(void){
 struct mt6397_chip chip={.regmap=&chip};struct device parent={.data=&chip};
 struct platform_device p={.dev={.parent=&parent,.of_node=&provider}};struct device d={.of_node=&consumer};
 struct pmic_efuse_data e={.num_efuse=6};
 reset();assert(probe(&p)==0);assert(seen.read_only&&seen.stride==2&&seen.word_size==2&&seen.size==256);
 int r=consume(&d,&e);
#if REPAIRED
 assert(r==0&&cell_get_count==1&&cell_put_count==1&&refs==0&&read_offset==0x6c&&read_bytes==12);assert(!memcmp(e.efuse_buff,calibration,12));
 for(int id=0;id<4;id++){struct pmic_cali_data c={.iio_chan_id=id};assert(mt6330_read_efuse(&d,&e,&c)==0);unsigned expected=(calibration[id+1]>>8)|((calibration[id+2]&31)<<8);assert(c.o_vts==(int)expected);}
 assert(cell_get_count==2&&cell_put_count==2&&refs==0&&e.degc_cali==33&&e.adc_cali_en==1&&e.o_slope_sign==1&&e.o_slope==13&&e.id==1);
 printf("PASS PMIC DT provider/core/consumer integration and unchanged calibration decoding");
#else
 assert(r==-ENOENT&&cell_get_count==0&&cell_put_count==0&&refs==0&&read_bytes==0);printf("PASS original direct-DT calibration registration failure reproduced\n");return 0;
#endif
 reset();struct nvmem_cell *c=nvmem_cell_get(&d,"t_e_data1@6c");assert(IS_ERR(c)&&PTR_ERR(c)==-EPROBE_DEFER&&refs==0);printf("PASS provider-not-ready remains deferred");
 reset();reg_error=-EIO;assert(probe(&p)==-EIO&&!provider_ready&&!cell_ready);printf("PASS register read error refuses registration");
 reset();dt_error=-EINVAL;assert(probe(&p)==-EINVAL&&!provider_ready&&!cell_ready);printf("PASS DT registration failure propagated");
 reset();assert(probe(&p)==0);wrong_name=1;c=nvmem_cell_get(&d,"not-a-cell");assert(IS_ERR(c)&&PTR_ERR(c)==-ENOENT&&cell_get_count==0&&refs==0);printf("PASS invalid cell identity fails");
 reset();assert(probe(&p)==0);short_read=1;e=(struct pmic_efuse_data){.num_efuse=6};assert(consume(&d,&e)==-EINVAL&&cell_get_count==1&&cell_put_count==1&&refs==0);printf("PASS short calibration refused with single release");
 reset();assert(probe(&p)==0);read_error=-EIO;e=(struct pmic_efuse_data){.num_efuse=6};assert(consume(&d,&e)==-EIO&&cell_get_count==1&&cell_put_count==1&&refs==0);printf("PASS calibration read error retained with single release");
 return 0;
}
