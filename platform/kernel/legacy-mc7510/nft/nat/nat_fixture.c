/* SPDX-License-Identifier: GPL-2.0-only */
#include "nat_bridge.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
struct held {void*net;const struct nb_stock_hook*p;struct nb_stock_hook saved;int active;};
static struct {struct nb_bridge b;struct held held[32];unsigned int count;int locked,fail_family,graces;char trace[128];unsigned int n;} f;
static unsigned int accept(void*p,void*s,const void*t){(void)p;(void)s;(void)t;return 1;}
static void event(char c){assert(f.n<sizeof(f.trace)-1);f.trace[f.n++]=c;}
static void lock(void*p){assert(p==&f&&!f.locked);f.locked=1;}
static void unlock(void*p){assert(p==&f&&f.locked);f.locked=0;}
static int reg(void*p,void*net,const struct nb_stock_hook*h)
{
 assert(p==&f&&f.locked&&h->hook==accept&&h->priv==(void*)0x1234);
 assert(h->pf==2||h->pf==10);assert(h->hooknum==0&&h->priority==-100);assert(!h->pad[0]&&!h->pad[1]&&!h->pad[2]);event(h->pf==10?'6':'4');
 assert(f.count<32);struct held*s=&f.held[f.count++];*s=(struct held){net,h,*h,0};
 if(f.fail_family==h->pf)return -12;
 s->active=1;return 0;
}
static void unreg(void*p,void*net,const struct nb_stock_hook*h)
{
 assert(p==&f&&f.locked);event(h->pf==2?'a':'b');int found=0;
 for(unsigned int i=0;i<f.count;i++)if(f.held[i].p==h&&f.held[i].active){
  assert(f.held[i].net==net&&!memcmp(&f.held[i].saved,h,sizeof(*h)));f.held[i].active=0;found++;
 }assert(found==1);
}
static void grace(void*p)
{
 assert(p==&f&&f.locked);event('G');f.graces++;
 for(unsigned int i=0;i<f.count;i++)assert(!memcmp(f.held[i].p,&f.held[i].saved,sizeof(struct nb_stock_hook)));
 /* Readers relinquish retired pointers only here; active references survive. */
 unsigned int j=0;for(unsigned int i=0;i<f.count;i++)if(f.held[i].active)f.held[j++]=f.held[i];f.count=j;
}
static void setup(void){memset(&f,0,sizeof(f));struct nb_backend b={&f,lock,unlock,reg,unreg,grace};assert(nb_init(&f.b,&b)==0);assert(nb_init(&f.b,&b)==-22);}
static struct nb_source_hook source(void){struct nb_source_hook s={.hook=accept,.priv=(void*)0x1234,.pf=1,.type=1,.hooknum=0,.priority=-100};return s;}
int main(void)
{
 struct nb_source_hook s=source();void*n=(void*)0x1111;void*n2=(void*)0x2222;
 setup();assert(nb_register(&f.b,n,&s)==0&&!strcmp(f.trace,"64"));
 assert(nb_register(&f.b,n,&s)==-17&&f.count==2);assert(nb_unregister(&f.b,n2,&s)==-2);
 s.hooknum=4;s.priority=999;s.type=0; /* unregister must use retained snapshots */
 assert(nb_unregister(&f.b,n,&s)==0&&!strcmp(f.trace,"64abG")&&!f.count);
 assert(nb_unregister(&f.b,n,&s)==-2);puts("NAT_BRIDGE_ORDER_SNAPSHOT_LIFETIME_PASS");
 setup();s=source();int key=0;assert(!nb_register_key(&f.b,n,&key,&s));memset(&s,0,sizeof(s));
 assert(!nb_unregister(&f.b,n,&key)&&!f.count);puts("NAT_BRIDGE_EXPLICIT_KEY_PASS");
 setup();s=source();f.fail_family=10;assert(nb_register(&f.b,n,&s)==-12&&!strcmp(f.trace,"6G")&&!f.count);
 f.fail_family=0;assert(nb_register(&f.b,n,&s)==0);assert(nb_shutdown(&f.b)==0&&!f.count);
 setup();f.fail_family=2;assert(nb_register(&f.b,n,&s)==-12&&!strcmp(f.trace,"64bG")&&!f.count);
 f.fail_family=0;assert(nb_register(&f.b,n,&s)==0);assert(nb_shutdown(&f.b)==0&&!f.count);puts("NAT_BRIDGE_FAILURE_UNWIND_PASS");
 setup();assert(!nb_register(&f.b,n,&s)&&!nb_register(&f.b,n2,&s));assert(!nb_unregister(&f.b,n,&s)&&f.count==2);
 assert(!nb_shutdown(&f.b)&&!f.count);assert(nb_register(&f.b,n,&s)==-108);puts("NAT_BRIDGE_NAMESPACE_SHUTDOWN_PASS");
 setup();struct nb_source_hook keys[NB_CAPACITY+1];for(unsigned int i=0;i<=NB_CAPACITY;i++)keys[i]=source();
 for(unsigned int i=0;i<NB_CAPACITY;i++)assert(!nb_register(&f.b,n,&keys[i]));
 unsigned int count=f.count;assert(nb_register(&f.b,n,&keys[NB_CAPACITY])==-28&&f.count==count);assert(!nb_shutdown(&f.b)&&!f.count);puts("NAT_BRIDGE_CAPACITY_PASS");
 setup();s=source();s.pf=2;assert(nb_register(&f.b,n,&s)==-22);s=source();s.hooknum=2;assert(nb_register(&f.b,n,&s)==-95);
 s=source();s.dev=n;assert(nb_register(&f.b,n,&s)==-95);s=source();s.type=2;assert(nb_register(&f.b,n,&s)==-95);
 s=source();s.hook=0;assert(nb_register(&f.b,n,&s)==-22);assert(!f.n&&!f.locked);
 puts("NAT_BRIDGE_ADMISSION_PASS");puts("NAT_BRIDGE_ALL_PASS");return 0;
}
