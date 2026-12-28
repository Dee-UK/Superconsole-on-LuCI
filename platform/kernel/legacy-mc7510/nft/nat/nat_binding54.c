/* SPDX-License-Identifier: GPL-2.0-only
 * Upstream 5.4 compile reference binding, not admitted for target loading.
 * In particular the stock net_generic view must be bound before target use.
 */
#include <linux/module.h>
#include <linux/mutex.h>
#include <net/net_namespace.h>
#include <net/netns/generic.h>
#include <net/netfilter/nf_nat.h>
#include <net/netfilter/nf_conntrack.h>
#include "nat_bridge.h"
struct nb_native {
 const struct nb_stock_hook *record;struct nf_hook_ops native;unsigned int phase;
};
struct nb_private {
 struct net *net;struct mutex mutex;struct nb_bridge bridge;
 struct nb_native records[NB_CAPACITY*2];
};
static unsigned int nb_id;
static struct nb_private *state(struct net*net){return net_generic(net,nb_id);}
static void lock(void*p){mutex_lock(&((struct nb_private*)p)->mutex);}
static void unlock(void*p){mutex_unlock(&((struct nb_private*)p)->mutex);}
static int reg(void*p,void*net,const struct nb_stock_hook*h)
{
 struct nb_private*s=p;struct nb_native*r=NULL;unsigned int i;int err;
 if(s->net!=net)return -EINVAL;
 for(i=0;i<ARRAY_SIZE(s->records);i++)if(!s->records[i].phase){r=&s->records[i];break;}
 if(!r)return -ENOSPC;
 r->record=h;r->phase=2;
 r->native=(struct nf_hook_ops){.hook=(nf_hookfn*)h->hook,.dev=h->dev,.priv=h->priv,.pf=h->pf,.hooknum=h->hooknum,.priority=h->priority};
 if(h->pf==NFPROTO_IPV6)err=nf_nat_ipv6_register_fn(net,&r->native);
 else err=nf_nat_ipv4_register_fn(net,&r->native);
 if(!err)r->phase=1;
 return err;
}
static void unreg(void*p,void*net,const struct nb_stock_hook*h)
{
 struct nb_private*s=p;unsigned int i;
 for(i=0;i<ARRAY_SIZE(s->records);i++)if(s->records[i].record==h&&s->records[i].phase==1){
  struct nb_native*r=&s->records[i];
  if(h->pf==NFPROTO_IPV6)nf_nat_ipv6_unregister_fn(net,&r->native);
  else nf_nat_ipv4_unregister_fn(net,&r->native);
  r->phase=2;return;
 }
 WARN_ON_ONCE(1);
}
static void grace(void*p)
{
 struct nb_private*s=p;unsigned int i;synchronize_net();
 for(i=0;i<ARRAY_SIZE(s->records);i++)if(s->records[i].phase==2)memset(&s->records[i],0,sizeof(s->records[i]));
}
int nf_nat_inet_register_fn(struct net*net,const struct nf_hook_ops*ops)
{
 struct nb_source_hook copy;
 if(!ops)return -EINVAL;
 copy=(struct nb_source_hook){.hook=(nb_hookfn)ops->hook,.dev=ops->dev,.priv=ops->priv,.pf=ops->pf,.type=0,.hooknum=ops->hooknum,.priority=ops->priority};
 return nb_register_key(&state(net)->bridge,net,ops,&copy);
}
EXPORT_SYMBOL_GPL(nf_nat_inet_register_fn);
void nf_nat_inet_unregister_fn(struct net*net,const struct nf_hook_ops*ops)
{WARN_ON_ONCE(nb_unregister(&state(net)->bridge,net,ops));}
EXPORT_SYMBOL_GPL(nf_nat_inet_unregister_fn);
static int __net_init nb_net_init(struct net*net)
{
 struct nb_private*s=state(net);struct nb_backend backend={s,lock,unlock,reg,unreg,grace};int r;
 s->net=net;mutex_init(&s->mutex);
 r=nf_ct_netns_get(net,NFPROTO_IPV4);if(r)return r;
 r=nf_ct_netns_get(net,NFPROTO_IPV6);if(r){nf_ct_netns_put(net,NFPROTO_IPV4);return r;}
 r=nb_init(&s->bridge,&backend);
 if(r){nf_ct_netns_put(net,NFPROTO_IPV6);nf_ct_netns_put(net,NFPROTO_IPV4);}return r;
}
static void __net_exit nb_net_exit(struct net*net)
{
 nb_shutdown(&state(net)->bridge);nf_ct_netns_put(net,NFPROTO_IPV6);nf_ct_netns_put(net,NFPROTO_IPV4);
}
static struct pernet_operations nb_ops={.init=nb_net_init,.exit=nb_net_exit,.id=&nb_id,.size=sizeof(struct nb_private)};
static int __init sc_nat_bridge_init(void){return register_pernet_subsys(&nb_ops);}
static void __exit sc_nat_bridge_exit(void){unregister_pernet_subsys(&nb_ops);rcu_barrier();}
MODULE_LICENSE("GPL");
module_init(sc_nat_bridge_init);
module_exit(sc_nat_bridge_exit);
