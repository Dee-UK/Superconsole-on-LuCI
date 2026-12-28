/* SPDX-License-Identifier: GPL-2.0-only */
#define _DEFAULT_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
typedef uint64_t phys_addr_t;
typedef uint64_t u64;
typedef uint32_t u32;
typedef int64_t loff_t;
#define U32_MAX UINT32_MAX
#define ATF_LOG_CTRL_BUF_SIZE 512
#define __user
#define THIS_MODULE NULL
#define HZ 100
#define unlikely(x) (x)
#define MTK_SIP_KERNEL_ATF_DEBUG 1
#define O_NONBLOCK 1
#define FMODE_READ 1
#define POLLIN 1
#define POLLRDNORM 2
#define POLLERR 4
#define POLLHUP 8
#define min(a,b) ((a)<(b)?(a):(b))
#define READ_ONCE(x) __atomic_load_n(&(x),__ATOMIC_ACQUIRE)
#define WRITE_ONCE(x,v) __atomic_store_n(&(x),(v),__ATOMIC_RELEASE)
#define check_add_overflow(a,b,d) __builtin_add_overflow((a),(b),(d))
#define DEFINE_MUTEX(n) pthread_mutex_t n=PTHREAD_MUTEX_INITIALIZER
#define mutex_lock(n) assert(!pthread_mutex_lock(n))
#define mutex_unlock(n) assert(!pthread_mutex_unlock(n))
#define wait_event_interruptible_timeout(q,c,t) ((c)?1:model_wait())
static int model_wait(void);
struct inode {int unused;};
struct file {void *private_data;unsigned f_flags,f_mode;};
typedef int poll_table;
struct platform_device {int unused;};
struct device_node {int unused;};
struct reserved_mem {phys_addr_t base,size;};
struct proc_dir_entry {int unused;};
struct miscdevice {int which;};
static struct miscdevice atf_log_dev={1},atf_raw_buf_dev={2};
static int atf_log_proc_ops,atf_raw_buf_proc_ops;
static DEFINE_MUTEX(atf_mutex);
static unsigned atf_log_wq;
static unsigned atf_raw_read_offset,atf_log_len;
static phys_addr_t atf_buf_phy_ctrl,atf_buf_len;
static unsigned char *atf_buf_vir_addr,*atf_log_vir_addr;
@@BOUNDS@@
@@CONTROL@@
static union atf_log_ctrl_t *atf_buf_vir_ctrl;
@@STATE@@
static struct device_node node;
static struct reserved_mem region;
static struct proc_dir_entry proc;
static int present,lookup_ok,refs,map_ok,map_calls,unmap_calls,fail_publish,publish_calls;
static int endpoints,proc_entries,time_calls,module_refs,copy_fail,open_error,signal_pending;
static u64 header_size;
static unsigned char *mapped;
static unsigned wait_entered;
struct arm_smccc_res {unsigned long a0;};
static int debug_calls;
static int kstrtoul_from_user(const char *b,size_t n,unsigned base,unsigned long *p){*p=1;return 0;}
static void arm_smccc_smc(unsigned long id,unsigned long a,unsigned long b,unsigned long c,unsigned long d,unsigned long e,unsigned long f,unsigned long g,struct arm_smccc_res *r){debug_calls++;}
static int atf_log_open(struct inode *,struct file *);
static void *ioremap_wc(phys_addr_t b,phys_addr_t s) {
 assert(!atf_validate_region(b,s));map_calls++;if(!map_ok)return NULL;
 assert(s<=8192);mapped=calloc(1,s);assert(mapped);((union atf_log_ctrl_t *)mapped)->info.atf_log_size=header_size;return mapped;
}
static void iounmap(void *p){assert(p==mapped);unmap_calls++;free(p);mapped=NULL;}
static struct device_node *of_find_compatible_node(void *a,void *b,const char *s){if(!present)return NULL;refs++;return &node;}
static struct reserved_mem *of_reserved_mem_lookup(struct device_node *n){assert(n==&node&&refs==1);return lookup_ok?&region:NULL;}
static void of_node_put(struct device_node *n){assert(n==&node&&refs==1);refs--;}
static bool try_module_get(void *m){module_refs++;return true;}
static void module_put(void *m){assert(module_refs>0);module_refs--;}
static int nonseekable_open(struct inode *i,struct file *f){return open_error;}
static int copy_to_user(void *dst,const void *src,size_t n) {
 assert(mapped && (const unsigned char *)src>=mapped && (const unsigned char *)src+n<=mapped+region.size);
 if(copy_fail)return 1;memcpy(dst,src,n);return 0;
}
static void poll_wait(struct file *f,unsigned *w,poll_table *p){}
static void wake_up_interruptible(unsigned *w){}
static void publication(void) {
 assert(mapped && atf_buf_vir_ctrl && !atf_online && atf_log_len==header_size);
 int before=module_refs;struct file f={0};assert(atf_log_open(NULL,&f)==-ENODEV);assert(module_refs==before);
}
static int misc_register(struct miscdevice *d){publication();if(++publish_calls==fail_publish)return -EEXIST;endpoints++;return 0;}
static void misc_deregister(struct miscdevice *d){assert(endpoints>0);endpoints--;}
static struct proc_dir_entry *proc_mkdir(const char *n,void *p){publication();if(++publish_calls==fail_publish)return NULL;proc_entries++;return &proc;}
static struct proc_dir_entry *proc_create(const char *n,int m,void *p,void *o){publication();if(++publish_calls==fail_publish)return NULL;proc_entries++;return &proc;}
static void proc_remove(struct proc_dir_entry *p){if(p)proc_entries=0;}
static int atf_time_sync_resume(void *p){time_calls++;return 0;}
static int model_wait(void){WRITE_ONCE(wait_entered,1);usleep(1000);return signal_pending?-EINTR:0;}
@@RUNTIME@@
@@LIFECYCLE@@
static void reset(void) {
 assert(!mapped && !module_refs && !endpoints && !proc_entries);
 present=lookup_ok=map_ok=1;map_calls=unmap_calls=refs=publish_calls=0;
 fail_publish=time_calls=copy_fail=open_error=signal_pending=debug_calls=0;header_size=1024;region=(struct reserved_mem){0x1000,2048};
}
static struct file opened(void) {
 struct file f={.f_flags=O_NONBLOCK,.f_mode=FMODE_READ};assert(!atf_log_open(NULL,&f));return f;
}
static ssize_t blocked_result;
static void *blocked_reader(void *p){char buf[8];loff_t pos=0;blocked_result=atf_log_read(p,buf,sizeof(buf),&pos);assert(!pos);return NULL;}
int main(void) {
 struct platform_device p={0};char out[8192];loff_t pos;
 for(unsigned i=0;i<10;i++) {
  reset();
  if(i==0)present=0;if(i==1)lookup_ok=0;if(i==2)region.base=0;
  if(i==3)region.size=512;if(i==4){region.base=UINT64_MAX-7;region.size=1024;}
  if(i==5)region.size=UINT64_MAX;if(i==6)map_ok=0;
  if(i==7)header_size=0;if(i==8)header_size=1537;if(i==9)header_size=UINT64_MAX;
  int r=atf_logger_probe(&p);assert(r==(i==0?-ENODEV:i==6?-ENOMEM:-EINVAL));
  assert(!refs&&!mapped&&!endpoints&&!proc_entries&&!atf_online&&!time_calls);
  assert(!publish_calls);assert(map_calls==unmap_calls+(i==6));
 }
 for(unsigned fail=1;fail<=5;fail++) {
  reset();fail_publish=fail;assert(atf_logger_probe(&p)==(fail<=2?-EEXIST:-ENOMEM));
  assert(!mapped&&!endpoints&&!proc_entries&&!atf_online&&!refs&&map_calls==unmap_calls&&time_calls==1);
 }
 reset();assert(!atf_logger_probe(&p));assert(endpoints==2&&proc_entries==3&&atf_online&&time_calls==1);
 assert(atf_logger_probe(&p)==-EBUSY&&mapped&&atf_online);
 struct file f=opened();assert(module_refs==1);
 pos=0;assert(atf_log_write(&f,"1",1,&pos)==1&&pos==1&&debug_calls==1);assert(!atf_log_ioctl(&f,0,0));
 pos=7;assert(atf_log_read(&f,out,1,&pos)==-EAGAIN&&pos==7);
 assert(!atf_log_read(&f,out,0,&pos));
 for(unsigned read=0;read<32;read++)for(unsigned write=0;write<32;write++)for(unsigned count=0;count<34;count++) {
  atf_log_len=32;for(unsigned j=0;j<32;j++)atf_log_vir_addr[j]=j;
  atf_buf_vir_ctrl->info.atf_read_offset=read;atf_buf_vir_ctrl->info.atf_write_offset=write;
  pos=0;unsigned available=(write+32-read)%32,want=count<available?count:available;
  ssize_t n=atf_log_read(&f,out,count,&pos);
  if(!available&&count){assert(n==-EAGAIN);continue;}
  assert(n==want&&pos==want&&atf_buf_vir_ctrl->info.atf_read_offset==(read+want)%32);
  for(unsigned k=0;k<want;k++)assert(out[k]==(read+k)%32);
 }
 atf_log_len=1024;
 for(unsigned i=0;i<3;i++) {
  atf_buf_vir_ctrl->info.atf_read_offset=i==0?1024:0;
  atf_buf_vir_ctrl->info.atf_write_offset=i==1?1024:1;
  if(i==2)atf_log_len=0;pos=9;
  assert(atf_log_read(&f,out,1,&pos)==-EIO&&pos==9);assert(atf_log_poll(&f,NULL)==POLLERR);
 }
 atf_log_len=1024;atf_buf_vir_ctrl->info.atf_read_offset=0;atf_buf_vir_ctrl->info.atf_write_offset=8;
 copy_fail=1;pos=9;assert(atf_log_read(&f,out,1,&pos)==-EFAULT&&pos==9&&!atf_buf_vir_ctrl->info.atf_read_offset);copy_fail=0;
 assert(atf_log_poll(&f,NULL)==(POLLIN|POLLRDNORM));
 atf_raw_read_offset=2049;assert(atf_raw_buf_read(&f,out,1,&pos)==-EIO&&pos==9);assert(atf_raw_buf_poll(&f,NULL)==POLLERR);
 atf_raw_read_offset=2048;assert(!atf_raw_buf_read(&f,out,1,&pos)&&pos==9);
 atf_raw_read_offset=2047;copy_fail=1;assert(atf_raw_buf_read(&f,out,2,&pos)==-EFAULT&&atf_raw_read_offset==2047&&pos==9);copy_fail=0;
 assert(atf_raw_buf_read(&f,out,2,&pos)==1&&atf_raw_read_offset==2048&&pos==10);
 /* An active blocking read must release its map lock and drain on removal. */
 atf_buf_vir_ctrl->info.atf_read_offset=atf_buf_vir_ctrl->info.atf_write_offset=0;f.f_flags=0;WRITE_ONCE(wait_entered,0);
 signal_pending=1;pos=10;assert(atf_log_read(&f,out,1,&pos)==-EINTR&&pos==10);signal_pending=0;
 pthread_t t;assert(!pthread_create(&t,NULL,blocked_reader,&f));while(!READ_ONCE(wait_entered))usleep(100);
 atf_logger_remove(&p);assert(!pthread_join(t,NULL)&&blocked_result==-ENODEV);
 assert(!mapped&&!endpoints&&!proc_entries&&!atf_online&&map_calls==unmap_calls);
 assert(atf_log_poll(&f,NULL)==(POLLERR|POLLHUP));assert(atf_raw_buf_read(&f,out,1,&pos)==-ENODEV);
 assert(atf_log_write(&f,"1",1,&pos)==-ENODEV&&debug_calls==1);assert(atf_log_ioctl(&f,0,0)==-ENODEV);
 assert(!atf_logger_probe(&p));assert(atf_raw_buf_read(&f,out,1,&pos)==-ENODEV);assert(atf_log_read(&f,out,1,&pos)==-ENODEV);assert(atf_raw_buf_poll(&f,NULL)==(POLLERR|POLLHUP));
 atf_log_release(NULL,&f);struct file raw={0};assert(!atf_raw_buf_open(NULL,&raw)&&!atf_raw_read_offset);atf_log_release(NULL,&raw);
 open_error=-EACCES;assert(atf_log_open(NULL,&raw)==-EACCES&&!module_refs);
 atf_logger_remove(&p);assert(!refs&&!module_refs&&!mapped&&!endpoints&&!proc_entries);
 puts("PASS actual ATF native callers: 34816 ring-copy cases, invalid DT/header/offsets, every publication failure, module refs, blocked-reader drain and stale-handle reprobe refusal");
}
