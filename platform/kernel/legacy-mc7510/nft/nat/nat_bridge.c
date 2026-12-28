/* SPDX-License-Identifier: GPL-2.0-only
 * Offline bridge core. Backend supplies serialization and real retirement.
 * IPv6 then IPv4 registration matches the retained 5.15 inet implementation.
 */
#include "nat_bridge.h"
#ifdef __KERNEL__
#include <linux/string.h>
#include <linux/stddef.h>
#else
#include <string.h>
#include <stddef.h>
#endif
_Static_assert(sizeof(struct nb_stock_hook)==40,"stock boundary size");
_Static_assert(offsetof(struct nb_stock_hook,pf)==24,"stock family");
_Static_assert(offsetof(struct nb_stock_hook,hooknum)==28,"stock hook number");
_Static_assert(offsetof(struct nb_stock_hook,priority)==32,"stock priority");
_Static_assert(sizeof(struct nb_source_hook)==40,"donor boundary size");
static int valid(const struct nb_source_hook*s)
{
 if(!s||!s->hook||s->pf!=1)return -22;
 if(s->dev||s->type>1)return -95;
 if(s->hooknum!=0&&s->hooknum!=1&&s->hooknum!=3&&s->hooknum!=4)return -95;
 return 0;
}
static void clone(struct nb_stock_hook*d,const struct nb_source_hook*s,unsigned int family)
{
 memset(d,0,sizeof(*d));d->hook=s->hook;d->dev=s->dev;d->priv=s->priv;
 d->pf=family;d->hooknum=s->hooknum;d->priority=s->priority;
}
int nb_init(struct nb_bridge*b,const struct nb_backend*ops)
{
 if(!b||!ops||b->ready||!ops->lock||!ops->unlock||!ops->reg||!ops->unreg||!ops->synchronize)return -22;
 memset(b,0,sizeof(*b));b->backend=*ops;b->ready=1;return 0;
}
static void retire(struct nb_bridge*b,struct nb_slot*s,int v4,int v6)
{
 s->phase=NB_RETIRING;
 if(v4)b->backend.unreg(b->backend.opaque,s->net,&s->v4);
 if(v6)b->backend.unreg(b->backend.opaque,s->net,&s->v6);
 /* Even a failed attempt may have published a transient record internally.
  * Retain both records until a real grace-period provider returns.
  */
 b->backend.synchronize(b->backend.opaque);memset(s,0,sizeof(*s));
}
int nb_register_key(struct nb_bridge*b,void*net,const void*key,const struct nb_source_hook*source)
{
 struct nb_source_hook snapshot;struct nb_slot*slot=0;unsigned int i;int r;
 if(!b||!b->ready||!net||!key||!source)return -22;
 snapshot=*source;r=valid(&snapshot);if(r)return r;
 b->backend.lock(b->backend.opaque);
 if(b->dying){r=-108;goto out;}
 for(i=0;i<NB_CAPACITY;i++){
  struct nb_slot*s=&b->slots[i];
  if(s->phase!=NB_FREE&&s->key==key&&s->net==net){r=-17;goto out;}
  if(s->phase==NB_FREE&&!slot)slot=s;
 }
 if(!slot){r=-28;goto out;}
 slot->key=key;slot->net=net;slot->phase=NB_STARTING;
 clone(&slot->v6,&snapshot,10);clone(&slot->v4,&snapshot,2);
 r=b->backend.reg(b->backend.opaque,net,&slot->v6);
 if(r){retire(b,slot,0,0);goto out;}
 r=b->backend.reg(b->backend.opaque,net,&slot->v4);
 if(r){retire(b,slot,0,1);goto out;}
 slot->phase=NB_ACTIVE;
out:b->backend.unlock(b->backend.opaque);return r;
}
int nb_register(struct nb_bridge*b,void*net,const struct nb_source_hook*source)
{return nb_register_key(b,net,source,source);}
int nb_unregister(struct nb_bridge*b,void*net,const void*key)
{
 unsigned int i;int r=-2;
 if(!b||!b->ready||!net||!key)return -22;
 b->backend.lock(b->backend.opaque);
 for(i=0;i<NB_CAPACITY;i++)if(b->slots[i].phase==NB_ACTIVE&&b->slots[i].key==key&&b->slots[i].net==net){
  retire(b,&b->slots[i],1,1);r=0;break;
 }
 b->backend.unlock(b->backend.opaque);return r;
}
int nb_shutdown(struct nb_bridge*b)
{
 unsigned int i;if(!b||!b->ready)return -22;
 b->backend.lock(b->backend.opaque);b->dying=1;
 for(i=0;i<NB_CAPACITY;i++)if(b->slots[i].phase==NB_ACTIVE)retire(b,&b->slots[i],1,1);
 b->backend.unlock(b->backend.opaque);return 0;
}
