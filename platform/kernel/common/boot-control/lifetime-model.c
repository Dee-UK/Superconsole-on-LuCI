/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual frontend helpers; Linux device/NVMEM references are model boundaries. */
#include "control.h"
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#ifndef EUCLEAN
#define EUCLEAN 117
#endif
struct device { unsigned int references; void (*release)(struct device *); };
struct nvmem_device { unsigned int references; struct device *parent; };
struct mutex { pthread_mutex_t native; };
static void mutex_lock(struct mutex *p) { assert(!pthread_mutex_lock(&p->native)); }
static void mutex_unlock(struct mutex *p) { assert(!pthread_mutex_unlock(&p->native)); }
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define dev_err_ratelimited(...) ((void)0)
#define CAP_SYS_BOOT 22
static int capable(int cap) { assert(cap==CAP_SYS_BOOT);return 1; }
static unsigned int freed;
static void kvfree(void *p) { free(p); }
static void kfree(void *p) { freed++;free(p); }
static void device_put(struct device *p) { assert(p->references);if (!--p->references) p->release(p); }
static void device_unregister(struct device *p) { device_put(p); }
static void nvmem_unregister(struct nvmem_device *p)
{ assert(p->references);if (!--p->references) device_put(p->parent); }
/* STATE */
static pthread_mutex_t barrier=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t condition=PTHREAD_COND_INITIALIZER;
static bool entered, release_io;
static atomic_bool stop_started, stop_done;
static bool backing_dead;
static unsigned int accesses,cases;
static void io(const struct sc_ab0_control *c,struct sc_ab0_tx_report *r)
{
	assert(c->context && !backing_dead); accesses++;
	assert(!pthread_mutex_lock(&barrier));entered=true;assert(!pthread_cond_broadcast(&condition));
	while(!release_io)assert(!pthread_cond_wait(&condition,&barrier));
	assert(!pthread_mutex_unlock(&barrier));memset(r,0,sizeof(*r));r->result=SC_AB0_TX_OK;
}
enum sc_ab0_tx_result sc_lk_ab0_control_read(const struct sc_ab0_control *c,size_t off,sc_ab0_byte *v,size_t n,struct sc_ab0_tx_report *r)
{ assert(!off && n==1);io(c,r);*v=0;return r->result; }
enum sc_ab0_tx_result sc_lk_ab0_control_write(const struct sc_ab0_control *c,size_t off,const sc_ab0_byte *v,size_t n,int authorised,struct sc_ab0_tx_report *r)
{ assert(!off && n==1 && !*v && authorised==1);io(c,r);return r->result; }
/* HELPERS */
struct request {struct sc_ab0_nvmem *state;bool write;int result;};
static void *request(void *data)
{ struct request *r=data;uint8_t value=0;r->result=r->write?sc_ab0_write(r->state,0,&value,1):sc_ab0_read(r->state,0,&value,1);return NULL; }
static void *stop(void *data)
{ atomic_store(&stop_started,true);sc_ab0_stop(data);atomic_store(&stop_done,true);return NULL; }
static void one(unsigned int clients,bool write,bool concurrent)
{
	struct sc_ab0_nvmem *s=calloc(1,sizeof(*s));assert(s);
	struct nvmem_device n={1+clients,&s->provider};
	s->provider=(struct device){2,sc_ab0_release};s->nvmem=&n;
	assert(!pthread_mutex_init(&s->lock.native,NULL));s->control.context=&n;
	s->control.page=malloc(1);s->control.snapshot=malloc(1);s->control.scratch=malloc(1);
	assert(s->control.page && s->control.snapshot && s->control.scratch);
	entered=false;release_io=!concurrent;backing_dead=false;accesses=freed=0;
	atomic_store(&stop_started,false);atomic_store(&stop_done,false);
	struct request r={s,write,-1};pthread_t reader,stopper;
	if(concurrent) {
		assert(!pthread_create(&reader,NULL,request,&r));
		assert(!pthread_mutex_lock(&barrier));while(!entered)assert(!pthread_cond_wait(&condition,&barrier));assert(!pthread_mutex_unlock(&barrier));
		assert(!pthread_create(&stopper,NULL,stop,s));
		while(!atomic_load(&stop_started)) { }
		assert(!atomic_load(&stop_done));
		assert(!pthread_mutex_lock(&barrier));release_io=true;assert(!pthread_cond_broadcast(&condition));assert(!pthread_mutex_unlock(&barrier));
		assert(!pthread_join(reader,NULL));assert(!pthread_join(stopper,NULL));
	} else {request(&r);sc_ab0_stop(s);}
	assert(r.result==0 && accesses==1);backing_dead=true;
	if(clients) {
		assert(!freed && s->provider.references==1 && s->stopped && !s->control.context);
		for(unsigned int i=0;i<clients;i++) {
			uint8_t value=99;
			assert(sc_ab0_read(s,0,&value,1)==-ENODEV && value==99);
			value=0;assert(sc_ab0_write(s,0,&value,1)==-ENODEV);
			sc_ab0_stop(s);assert(accesses==1 && !freed);nvmem_unregister(&n);
		}
	}
	assert(freed==1 && !n.references);cases++;
}
int main(void)
{
	for(unsigned int clients=0;clients<=8;clients++)for(unsigned int write=0;write<2;write++)for(unsigned int concurrent=0;concurrent<2;concurrent++)one(clients,write,concurrent);
	printf("PASS NVMEM_LIFETIME %u cases; device/NVMEM references and backing IO modeled\n",cases);
}
