/* Profile-validated Quectel SDK configuration transaction. No transport ownership. */
#ifndef SUPERCONSOLE_RADIO_POLICY_H
#define SUPERCONSOLE_RADIO_POLICY_H
#include <stdint.h>
#include <string.h>
#include "band-packet.h"

struct radio_policy {
 unsigned char bands[168];
 unsigned char mode;
 int32_t nr;
};
struct radio_policy_ops {
 int (*get_bands)(void *), (*get_mode)(void *), (*get_nr)(void *);
 int (*set_bands)(void *), (*set_mode)(void *), (*set_nr)(void *);
};
struct radio_policy_result { int verified, restore_attempted, restore_verified, band_code; };
static int radio_nr_valid(int32_t nr){return nr==1||nr==3||nr==5||nr==7;}
static int radio_policy_read(const struct radio_policy_ops *ops,struct radio_policy *out){
 _Alignas(8) unsigned char bands[512]={0},mode[64]={0},nr[64]={0};
 if(ops->get_bands(bands)||ops->get_mode(mode)||ops->get_nr(nr))return 0;
 int32_t policy=(int32_t)((uint32_t)nr[0]|((uint32_t)nr[1]<<8)|((uint32_t)nr[2]<<16)|((uint32_t)nr[3]<<24));
 if(!radio_nr_valid(policy))return 0;
 memcpy(out->bands,bands,168);out->mode=mode[0];out->nr=policy;return 1;
}
static int radio_policy_equal(const struct radio_policy *a,const struct radio_policy *b){
 return !memcmp(a->bands+8,b->bands+8,160)&&a->mode==b->mode&&a->nr==b->nr;
}
static struct radio_policy_result radio_policy_apply(const struct radio_policy_ops *ops,
 const struct radio_policy *before,const struct radio_policy *target){
 struct radio_policy_result r={0};struct radio_policy after={0};
 r.band_code=write_band_changes(ops->set_bands,before->bands,target->bands);
 int32_t nr=target->nr;unsigned char mode=target->mode;
 int failed=r.band_code!=0;
 if(!failed&&before->nr!=nr&&ops->set_nr(&nr))failed=1;
 if(!failed&&before->mode!=mode&&ops->set_mode(&mode))failed=1;
 if(!failed&&radio_policy_read(ops,&after)&&radio_policy_equal(&after,target)){
  r.verified=1;return r;
 }
 r.restore_attempted=1;
 /* Attempt every restoration even if another setter failed. Never replay the request. */
 int bands_ok=write_band_changes(ops->set_bands,target->bands,before->bands)==0;
 nr=before->nr;mode=before->mode;
 int nr_ok=ops->set_nr(&nr)==0;int mode_ok=ops->set_mode(&mode)==0;
 r.restore_verified=bands_ok&&nr_ok&&mode_ok&&radio_policy_read(ops,&after)&&radio_policy_equal(&after,before);
 return r;
}
#endif
