/* Test-only kernel/USB boundary. Actual gserial and TTY functions are inserted.
 * Host pthreads/ASan model scheduling and allocation; no device is accessed. */
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define GFP_KERNEL 0
#define HZ 100
#define GS_CLOSE_TIMEOUT 15
#define WRITE_BUF_SIZE 8192
#define MAX_U_SERIAL_PORTS 4
#define cpu_to_le32(n) ((uint32_t)(n))
#define USB_CDC_NO_PARITY 0
#define USB_CDC_1_STOP_BITS 0
#define TTY_DRIVER_TYPE_PTY 99
#define PTY_TYPE_SLAVE 99
#define CHECK_TTY_COUNT 1
#define container_of(p,t,n) ((t *)((char *)(p)-offsetof(t,n)))
#define ERR_PTR(n) ((void *)(intptr_t)(n))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>(uintptr_t)-4096)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
static int warnings, frees, allocation_error, install_error, register_error;
#define WARN_ON(x) ((x)?(warnings++,1):0)
#define WARN_ON_ONCE(x) WARN_ON(x)
struct mutex {pthread_mutex_t native;};
static void mutex_init(struct mutex *m){assert(!pthread_mutex_init(&m->native,NULL));}
static void mutex_lock(struct mutex *m){assert(!pthread_mutex_lock(&m->native));}
static void mutex_unlock(struct mutex *m){assert(!pthread_mutex_unlock(&m->native));}
#define spin_lock_init mutex_init
#define spin_lock_irq mutex_lock
#define spin_unlock_irq mutex_unlock
#define spin_lock mutex_lock
#define spin_unlock mutex_unlock
struct list_head {struct list_head *next,*prev;};
#define INIT_LIST_HEAD(p) do{(p)->next=(p);(p)->prev=(p);}while(0)
#define list_for_each(p,h) for(p=(h)->next;p!=(h);p=p->next)
struct kref {int refs;};
struct tty_struct;struct tty_port;struct file;
struct tty_port_operations {void (*destruct)(struct tty_port *);};
struct tty_port {struct kref kref;int count,kopened;struct tty_struct *tty,*itty;void *xmit_buf;const struct tty_port_operations *ops;};
struct kfifo {void *data;};
struct usb_cdc_line_coding {unsigned dwDTERate;unsigned char bCharFormat,bParityType,bDataBits;};
struct gserial {void (*connect)(struct gserial *),(*disconnect)(struct gserial *);};
struct gs_port {struct tty_port port;struct mutex port_lock;struct gserial *port_usb;
 unsigned char port_num;struct kfifo port_write_buf;int drain_wait,close_wait,push;
 struct list_head read_pool,read_queue,write_pool;bool suspended,start_delayed;
 unsigned open_close_failures,hangup_close_credits;struct usb_cdc_line_coding port_line_coding;};
struct portmaster {struct mutex lock;struct gs_port *port;bool reserved;};
static struct portmaster ports[MAX_U_SERIAL_PORTS];
struct tty_driver {struct tty_port *ports[MAX_U_SERIAL_PORTS];int type,subtype;};
struct tty_operations {void (*close)(struct tty_struct *,struct file *);void (*hangup)(struct tty_struct *);};
struct tty_struct {unsigned long flags;struct mutex lock;const struct tty_operations *ops;struct{struct mutex lock;void *session,*pgrp;int pktstatus;}ctrl;int index,count;struct tty_driver *driver;void *driver_data;
 struct tty_port *port;struct mutex files_lock;struct list_head tty_files;struct tty_struct *link;};
struct file_operations {void (*write_iter)(void);};
struct file {const struct file_operations *f_op;};struct device {int unused;};
static void tty_write(void){}static void redirected_tty_write(void){}
static const struct file_operations tty_fops={.write_iter=tty_write},console_fops={.write_iter=redirected_tty_write},hung_up_tty_fops={0};
#define TTY_HUPPED 0
#define TTY_HUPPING 1
#define TTY_THROTTLED 2
#define TTY_DO_WRITE_WAKEUP 3
static int test_bit(unsigned b,const unsigned long *p){return !!(*p&(1UL<<b));}
static void set_bit(unsigned b,unsigned long *p){*p|=1UL<<b;}
static void clear_bit(unsigned b,unsigned long *p){*p&=~(1UL<<b);}
static void tty_lock(struct tty_struct *t){mutex_lock(&t->lock);}
static void tty_unlock(struct tty_struct *t){mutex_unlock(&t->lock);}
struct tty_file_private {struct file *file;struct list_head list;};
#define list_for_each_entry(p,h,m) for(p=container_of((h)->next,__typeof__(*p),m);&(p)->m!=(h);p=container_of((p)->m.next,__typeof__(*p),m))
static struct file *tty_release_redirect(struct tty_struct *t){return NULL;}
static int tty_signal_session_leader(struct tty_struct *t,int session){return 0;}
static void tty_kref_put(struct tty_struct *t){}
static void tty_ldisc_hangup(struct tty_struct *t,bool console){}
static void __tty_fasync(int fd,struct file *f,int on){}
static void put_pid(void *p){}
static void fput(struct file *f){}

static struct tty_driver driver,*gs_tty_driver=&driver;
static void *kzalloc(size_t n,int flags){return calloc(1,n);}
static void kfree(void *p){if(p){frees++;free(p);}}
static bool kfifo_initialized(struct kfifo *b){return b->data!=NULL;}
static int kfifo_alloc(struct kfifo *b,int size,int flags){if(allocation_error)return -ENOMEM;b->data=malloc(size);return b->data?0:-ENOMEM;}
static int kfifo_len(struct kfifo *b){return 0;}
static void kfifo_free(struct kfifo *b){free(b->data);b->data=NULL;}
static void kfifo_reset(struct kfifo *b){}
#define INIT_DELAYED_WORK(p,f) ((void)0)
#define init_waitqueue_head(p) ((void)0)
#define cancel_delayed_work_sync(p) ((void)0)
#define wake_up(p) ((void)0)
#define wait_event(q,c) do{int loops=0;while(!(c)){assert(++loops<5000);usleep(1000);}}while(0)
#define wait_event_interruptible_timeout(q,c,t) wait_event(q,c)
static void gs_start_io(struct gs_port *p){}
static void gs_console_exit(struct gs_port *p){}
static void free_page(unsigned long p){free((void *)p);}
static void tty_port_destroy(struct tty_port *p){}
static void tty_port_init(struct tty_port *p){memset(p,0,sizeof(*p));p->kref.refs=1;}
static struct tty_port *tty_port_get(struct tty_port *p){assert(p->kref.refs>0);p->kref.refs++;return p;}
static void kref_put(struct kref *r,void(*fn)(struct kref *)){assert(r->refs>0);if(--r->refs==0)fn(r);}
static int tty_standard_install(struct tty_driver *d,struct tty_struct *t){return install_error?-EIO:0;}
static int tty_port_kopened(struct tty_port *p){return p->kopened;}
// Preserve warning arguments so GCC cannot elide the actual stale port read.
#define tty_warn(tty, ...) fprintf(stderr, __VA_ARGS__)
static struct device *tty_port_register_device(struct tty_port *p,struct tty_driver *d,int n,void *parent){
 static struct device dev;if(register_error)return ERR_PTR(-EIO);d->ports[n]=p;return &dev;
}
static void tty_unregister_device(struct tty_driver *d,int n){}

/* ACTUAL_FUNCTIONS */

static void installed(struct tty_struct *t,int index){
 memset(t,0,sizeof(*t));t->index=index;t->driver=&driver;t->count=1;
 mutex_init(&t->lock);mutex_init(&t->ctrl.lock);mutex_init(&t->files_lock);INIT_LIST_HEAD(&t->tty_files);
#if REPAIRED
 assert(gs_install(&driver,t)==0);
#else
 t->port=driver.ports[index];assert(tty_standard_install(&driver,t)==0);
#endif
 t->port->kopened=1;
}
static int allocate(void){unsigned char n=255;assert(gserial_alloc_line_no_console(&n)==0);return n;}
static void cleanup(struct tty_struct *t){
 t->port->itty=NULL;
#if REPAIRED
 gs_cleanup(t);
#endif
}
static void *retire(void *arg){gserial_free_line((uintptr_t)arg);return NULL;}
static pthread_t retiring(int n){
 pthread_t th;assert(!pthread_create(&th,NULL,retire,(void *)(uintptr_t)n));
 for(int i=0;;i++){mutex_lock(&ports[n].lock);bool gone=ports[n].port==NULL;mutex_unlock(&ports[n].lock);if(gone)break;assert(i<5000);usleep(1000);}return th;
}
#ifndef HANGUP_TEST
int main(int argc,char **argv){
 for(int i=0;i<MAX_U_SERIAL_PORTS;i++)mutex_init(&ports[i].lock);
 struct tty_struct tty;struct file f={0};int n=allocate();installed(&tty,n);
 assert(gs_open(&tty,&f)==0);gs_close(&tty,&f);assert(tty.port->count==0);
 gserial_free_line(n);
 /* Native TTY bookkeeping runs after the driver count reached zero. */
 check_tty_count(&tty,"post-close-before-tty-cleanup");
#if !REPAIRED
 abort(); /* ASan must report the actual stale TTY port read above. */
#else
 assert(frees==0 && ports[n].reserved && !ports[n].port);
 assert(gs_open(&tty,&f)==-ENODEV);gs_close(&tty,&f);assert(!warnings);
 assert(IS_ERR(gs_port_alloc(n,&(struct usb_cdc_line_coding){0})));
 cleanup(&tty);assert(frees==1 && !ports[n].reserved && !driver.ports[n]);
 /* Install/unbind before the first open, including failed-open close credit. */
 n=allocate();installed(&tty,n);gserial_free_line(n);assert(gs_open(&tty,&f)==-ENODEV);gs_close(&tty,&f);check_tty_count(&tty,"failed-open");cleanup(&tty);assert(frees==2 && !warnings);
 /* Allocation failure does not consume another successful open. */
 n=allocate();installed(&tty,n);allocation_error=1;assert(gs_open(&tty,&f)==-ENOMEM);allocation_error=0;gs_close(&tty,&f);assert(tty.port->count==0 && !warnings);gserial_free_line(n);cleanup(&tty);
 /* A real retirement overlaps TTY activity; failed and good closes can mix. */
 n=allocate();installed(&tty,n);assert(!gs_open(&tty,&f));assert(!gs_open(&tty,&f));
 pthread_t th=retiring(n);assert(gs_open(&tty,&f)==-ENODEV);
 gs_close(&tty,&f);assert(tty.port->count==2);gs_close(&tty,&f);assert(tty.port->count==1);gs_close(&tty,&f);assert(tty.port->count==0);
 assert(!pthread_join(th,NULL));check_tty_count(&tty,"retired-live-tty");cleanup(&tty);assert(!warnings);
 /* Kernel registration and install errors release their references once. */
 register_error=1;unsigned char line=255;int before=frees;assert(gserial_alloc_line_no_console(&line)==-EIO);assert(frees==before+1);register_error=0;
 for(int i=0;i<MAX_U_SERIAL_PORTS;i++)assert(!ports[i].reserved && !ports[i].port && !driver.ports[i]);
 n=allocate();memset(&tty,0,sizeof(tty));tty.index=n;install_error=1;assert(gs_install(&driver,&tty)==-EIO);install_error=0;assert(ports[n].port->port.kref.refs==1);gserial_free_line(n);
 /* Unexpected close underflow is still diagnosed, not suppressed. */
 n=allocate();installed(&tty,n);gs_close(&tty,&f);assert(warnings==1);gserial_free_line(n);cleanup(&tty);
 printf("7 actual gserial/TTY lifecycle scenarios passed; genuine underflow WARN retained\n");
 return 0;
#endif
}

#endif
