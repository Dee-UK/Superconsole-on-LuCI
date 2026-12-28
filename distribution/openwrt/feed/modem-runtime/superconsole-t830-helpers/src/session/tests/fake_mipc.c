/* Stateful modem boundary; owned request/decoder/serializer are unmodified. */
#include "mipc_msg_host.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
struct state { unsigned sw, hw, active, epoch, data_allow; uint8_t config[6]; char apn[101]; uint8_t pdp, roaming, auth; };
struct message { uint16_t id; uint8_t cid, reason; unsigned result; uint8_t storage[128]; char apn[100]; unsigned fields; uint32_t bearer; uint8_t pdp, roaming, auth; };
static struct state state;
static unsigned allocated, freed;
static const char *scenario(void) {
  static char value[64]; const char *control=getenv("ER701_FAKE_CONTROL");
  if(control){FILE *f=fopen(control,"r");if(f){int ok=fgets(value,sizeof(value),f)!=NULL;fclose(f);if(ok){value[strcspn(value,"\r\n")]=0;return value;}}}
  const char *s=getenv("ER701_FAKE_SCENARIO"); return s?s:"valid";
}
static int is(const char *s) { return !strcmp(scenario(),s); }
static unsigned family(void) {
  return is("family_ipv4") ? 1 : is("family_ipv6") ? 2 : state.pdp;
}
static void audit(const char *s, unsigned a, unsigned b) {
  FILE *f=fopen(getenv("ER701_FAKE_AUDIT"),"a");
  if (!f) _exit(90);
  fprintf(f,"%s %u %u\n",s,a,b); fclose(f);
}
static void save(void) {
  FILE *f=fopen(getenv("ER701_FAKE_STATE"),"wb");
  if (!f || fwrite(&state,sizeof(state),1,f)!=1) _exit(91);
  fclose(f);
}
static int handshake(unsigned command) {
  const char *enabled=getenv("ER701_MODEM_HANDSHAKE");
  if(!enabled||strcmp(enabled,"1"))return 1;
  char request[512],ack[512];
  snprintf(request,sizeof(request),"%s.eif-request",getenv("ER701_FAKE_STATE"));
  snprintf(ack,sizeof(ack),"%s.eif-ack",getenv("ER701_FAKE_STATE"));
  FILE *f=fopen(request,"w");if(!f)_exit(110);
  fprintf(f,"%u %u\n",state.epoch,command);fclose(f);
  if(command==1 && getenv("ER701_DOWN_NOTIFICATION"))return 1;
  for(unsigned i=0;i<300;i++){
    unsigned epoch=0,cmd=99;f=fopen(ack,"r");
    int ok=f&&fscanf(f,"%u %u",&epoch,&cmd)==2;if(f)fclose(f);
    if(ok&&epoch==state.epoch&&cmd==command)return 1;
    usleep(10000);
  }
  audit("handshake-timeout",state.epoch,command);return 0;
}
int32_t mipc_init(const char *name) {
  if (strcmp(name,"mipc_wan_cli")) _exit(92);
  FILE *f=fopen(getenv("ER701_FAKE_STATE"),"rb");
  if (f) { if(fread(&state,sizeof(state),1,f)!=1)_exit(93); fclose(f); }
  else { memset(&state,0,sizeof(state)); state.hw=1; state.config[2]=1; }
  if (is("hardware_off")) state.hw=0;
  if (is("init_failure")) return -1;
  if (is("init_deadline")) raise(SIGALRM);
  puts("vendor chatter"); return 0;
}
void mipc_deinit(void) { if (allocated!=freed) _exit(94); save(); }
mipc_msg_t *mipc_msg_init(uint16_t id,mipc_msg_sim_ps_id_enum sim) {
  if (sim!=MIPC_MSG_PS0 ||
      (id!=MIPC_NW_GET_RADIO_STATE_REQ && id!=MIPC_NW_SET_RADIO_STATE_REQ &&
       id!=MIPC_DATA_ACT_CALL_REQ && id!=MIPC_DATA_GET_CALL_REQ && id!=MIPC_DATA_DEACT_CALL_REQ &&
       id!=MIPC_DATA_GET_CONFIG_REQ && id!=MIPC_DATA_SET_CONFIG_REQ && id!=MIPC_DATA_SET_DATA_ALLOW_REQ &&
       id!=MIPC_NW_GET_PS_REQ && id!=MIPC_NW_GET_IA_STATUS_REQ)) _exit(95);
  if (is("request_oom")) return NULL;
  struct message *m=calloc(1,sizeof(*m)); if(m){m->id=id;allocated++;} return (mipc_msg_t*)m;
}
void mipc_msg_deinit(mipc_msg_t *m) { if(m){freed++;free(m);} }
mipc_msg_api_result_enum mipc_msg_add_tlv(mipc_msg_t *opaque,uint16_t type,uint16_t n,const void *p) {
  struct message *m=(struct message*)opaque;
  if (!p) _exit(96);
  audit("tlv",type,n);
  if (is("encode_failure")) return MIPC_MSG_API_RESULT_FAIL;
  if(m->id==MIPC_NW_SET_RADIO_STATE_REQ) {
    if(type!=MIPC_NW_SET_RADIO_STATE_REQ_T_SW_STATE||n!=1||*(const uint8_t*)p!=1)_exit(97);
    m->fields=1;
  } else if(m->id==MIPC_DATA_GET_CALL_REQ||m->id==MIPC_DATA_DEACT_CALL_REQ) {
    if(n!=1)_exit(98);
    if(type==MIPC_DATA_GET_CALL_REQ_T_ID){m->cid=*(const uint8_t*)p;m->fields|=1;}
    else if(m->id==MIPC_DATA_DEACT_CALL_REQ&&type==MIPC_DATA_DEACT_CALL_REQ_T_DEACT_REASON){
      m->reason=*(const uint8_t*)p;if(m->reason!=6)_exit(114);m->fields|=2;audit("local-release",m->cid,m->reason);
    } else _exit(98);
  } else if(m->id==MIPC_DATA_SET_CONFIG_REQ) {
    unsigned index=type-MIPC_DATA_SET_CONFIG_REQ_T_MOBILE_DATA;
    if(index>5||n!=1||*(const uint8_t*)p!=(index?2:1)||(m->fields&(1u<<index)))_exit(103);
    m->fields|=1u<<index;
  } else if(m->id==MIPC_DATA_ACT_CALL_REQ) {
    unsigned index=99;uint32_t wanted=0;
    if(type==MIPC_DATA_ACT_CALL_REQ_T_APN){index=0;if(n!=100)_exit(99);memcpy(m->apn,p,100);}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_APN_TYPE){index=1;wanted=1;if(n!=4)_exit(99);}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_PDP_TYPE){index=2;wanted=*(const uint8_t*)p;if(n!=1||wanted<1||wanted>3)_exit(99);m->pdp=wanted;}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_ROAMING_TYPE){index=3;wanted=*(const uint8_t*)p;if(n!=1||wanted<1||wanted>3)_exit(99);m->roaming=wanted;}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_AUTH_TYPE){index=4;wanted=*(const uint8_t*)p;if(n!=1||wanted>3)_exit(99);m->auth=wanted;}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_USERID){index=5;if(n!=MIPC_MAX_USERID_LEN)_exit(99);}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_PASSWORD){index=6;if(n!=MIPC_MAX_PASSWORD_LEN)_exit(99);}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_IPV4V6_FALLBACK){index=7;wanted=m->pdp==2?0:1;if(n!=1)_exit(99);}
    else if(type==MIPC_DATA_ACT_CALL_REQ_T_BEARER_BITMASK){index=8;if(n!=4)_exit(99);memcpy(&m->bearer,p,4);wanted=m->bearer;audit("bearer",m->bearer,0);}
    if(index==99 || (m->fields&(1u<<index)))_exit(99);
    if(index==0){size_t len=strnlen(p,n);for(size_t i=len;i<n;i++)if(((const uint8_t*)p)[i])_exit(99);}
    else if(index==5||index==6){
      const char *expected=getenv(index==5?"ER701_EXPECT_USER":"ER701_EXPECT_PASSWORD");
      if(!expected)expected="";
      size_t used=strlen(expected);if(used>=n||memcmp(p,expected,used))_exit(99);
      for(size_t i=used;i<n;i++)if(((const uint8_t*)p)[i])_exit(99);
    }
    else {uint32_t actual=0;if(n<=4)memcpy(&actual,p,n);else for(unsigned i=0;i<n;i++)actual|=((const uint8_t*)p)[i];if(actual!=wanted)_exit(99);}
    m->fields|=1u<<index;
  } else _exit(99);
  return MIPC_MSG_API_RESULT_SUCCESS;
}
void mipc_msg_set_timeout_once(uint32_t n) { if(n<1000||n>30000)_exit(100); }
mipc_msg_t *mipc_msg_sync_timeout(mipc_msg_t *opaque) {
  struct message *q=(struct message*)opaque; audit("request",q->id,q->cid);
  int handshake_ok=1;
  if(q->id==MIPC_NW_SET_RADIO_STATE_REQ) {
    if(q->fields!=1 || !state.hw)_exit(101);
    if(is("radio_timeout"))return NULL;
    if(!is("radio_verify_off"))state.sw=1;
  }
  if(q->id==MIPC_DATA_ACT_CALL_REQ) {
    if(q->fields!=511 || !state.hw || !state.sw)_exit(102);
    if(state.config[0]==1&&state.data_allow&&q->bearer&&!is("data_resource_reject")&&!is("activation_failure")&&strncmp(q->apn,"fail.invalid",100)&&!state.active){state.active=1;state.epoch++;memcpy(state.apn,q->apn,100);state.pdp=q->pdp;state.roaming=q->roaming;state.auth=q->auth;audit("profile",q->pdp,q->roaming);audit("auth",q->auth,0);}
    save();if(state.active)handshake_ok=handshake(0);if(is("activation_timeout"))return NULL;
  }
  if(q->id==MIPC_DATA_SET_CONFIG_REQ){
    if(q->fields!=63)_exit(104);
    if(is("data_config_timeout"))return NULL;
    if(!is("data_enable_not_applied"))state.config[0]=1;
    if(is("data_policy_changed"))state.config[1]=1;
    save();
  }
  if(q->id==MIPC_DATA_SET_DATA_ALLOW_REQ){
    if(q->fields)_exit(105);
    if(!is("data_allow_failure"))state.data_allow=1;
    save();
  }
  if(q->id==MIPC_DATA_GET_CALL_REQ && is("query_timeout"))return NULL;
  if(q->id==MIPC_DATA_DEACT_CALL_REQ){if(q->fields!=1&&q->fields!=3)_exit(115);if(is("cleanup_timeout"))return NULL;handshake_ok=handshake(1);state.active=0;save();}
  struct message *r=calloc(1,sizeof(*r));if(!r)return NULL;allocated++;r->id=q->id;r->cid=q->cid;
  /* Captured ER701 default release: local call retires but the network's
   * last PDN is protected (0x1400AB). Explicit local release succeeds. */
  if(q->id==MIPC_DATA_DEACT_CALL_REQ&&is("last_pdn_guard")&&!(q->fields&2))r->result=1310891;
  if((q->id==MIPC_DATA_GET_CALL_REQ&&!state.active) ||
     (q->id==MIPC_DATA_ACT_CALL_REQ&&(is("activation_failure")||!strncmp(q->apn,"fail.invalid",100))) ||
     (q->id==MIPC_DATA_SET_DATA_ALLOW_REQ&&is("data_allow_failure")))r->result=1;
  if(q->id==MIPC_DATA_ACT_CALL_REQ&&(state.config[0]!=1||!state.data_allow))r->result=MIPC_RESULT_PDN_EXT_NETWORK_D2_CAUSE_D2PM_D2RM_REJ;
  if(q->id==MIPC_DATA_ACT_CALL_REQ&&is("data_resource_reject"))r->result=MIPC_RESULT_PDN_EXT_NETWORK_D2_CAUSE_D2PM_D2RM_REJ;
  if(q->id==MIPC_DATA_ACT_CALL_REQ&&!q->bearer)r->result=MIPC_RESULT_PDN_EXT_NETWORK_D2_CAUSE_D2PM_D2RM_REJ;
  if(!handshake_ok)r->result=MIPC_RESULT_PDN_EXT_NETWORK_D2_CAUSE_D2PM_D2RM_REJ;
  if(q->id==MIPC_NW_GET_PS_REQ&&is("diag_ps_failure"))r->result=1;
  return (mipc_msg_t*)r;
}
static void *number(struct message *m,uint32_t value,uint16_t n,uint16_t *length){memcpy(m->storage+1,&value,n);*length=n;return m->storage+1;}
void *mipc_msg_get_val_ptr(mipc_msg_t *opaque,uint16_t t,uint16_t *n) {
  struct message *m=(struct message*)opaque;*n=0;
  if(t==MIPC_T_RESULT){if(is("missing_result"))return NULL;return number(m,m->result,4,n);}
  if(m->id==MIPC_NW_GET_PS_REQ){
    if(t==MIPC_NW_GET_PS_CNF_T_TACH)return number(m,1,is("diag_bad_ps")?4:1,n);
    if(t==MIPC_NW_GET_PS_CNF_T_REG_INFO){mipc_nw_ps_reg_info_struct4 info={0};info.stat=1;info.rat=7;memcpy(m->storage+1,&info,sizeof(info));*n=is("diag_unknown_reg")?3:sizeof(info);return m->storage+1;}
    return NULL;
  }
  if(m->id==MIPC_NW_GET_IA_STATUS_REQ){
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_APN){static char apn[100]="seed.example";*n=is("diag_long_apn")?101:100;return apn;}
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_RAT)return number(m,7,1,n);
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_PDP_TYPE)return number(m,3,1,n);
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_AUTH_TYPE)return number(m,0,1,n);
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_USERID||t==MIPC_NW_GET_IA_STATUS_CNF_T_PASSWORD){
      static char empty[64]={0},secret[64]="SYNTHETIC-IA-CREDENTIAL-DO-NOT-EMIT";
      if(is("diag_credentials_missing"))return NULL;
      if(is("diag_credentials_partial")&&t==MIPC_NW_GET_IA_STATUS_CNF_T_PASSWORD)return NULL;
      *n=is("diag_credentials_oversized")?65:64;
      return is("diag_credentials_set")?secret:empty;
    }
    if(t==MIPC_NW_GET_IA_STATUS_CNF_T_CAUSE)return number(m,0,is("diag_bad_cause")?1:4,n);
    return NULL;
  }
  if(m->id==MIPC_NW_GET_RADIO_STATE_REQ){
    if(t==MIPC_NW_GET_RADIO_STATE_CNF_T_SW_STATE){if(is("radio_missing"))return NULL;return number(m,is("radio_bad_value")?2:state.sw,is("radio_bad_width")?4:1,n);}
    if(t==MIPC_NW_GET_RADIO_STATE_CNF_T_HW_STATE)return number(m,state.hw,1,n);
    return NULL;
  }
  if(m->id==MIPC_DATA_GET_CONFIG_REQ){
    unsigned index=t-MIPC_DATA_GET_CONFIG_CNF_T_MOBILE_DATA;
    if(index>5)return NULL;
    if(index==0&&is("data_config_missing"))return NULL;
    return number(m,is("data_config_bad_value")?3:state.config[index],is("data_config_bad_width")?4:1,n);
  }
  if(m->id==MIPC_DATA_ACT_CALL_REQ){
    if(t==MIPC_DATA_ACT_CALL_CNF_T_ID)return number(m,0,1,n);
    if(t==MIPC_DATA_ACT_CALL_CNF_T_INTERFACE_ID)return number(m,2,is("activation_bad_interface")?1:4,n);
    return NULL;
  }
  if(m->id!=MIPC_DATA_GET_CALL_REQ)return NULL;
  if(t==MIPC_DATA_GET_CALL_CNF_T_ID)return number(m,m->cid,1,n);
  if(t==MIPC_DATA_GET_CALL_CNF_T_APN){
    static char reported[100],wrong[100]="wrong.example";*n=100;
    if(is("query_mismatch")||is("cleanup_timeout"))return wrong;
    if(is("network_apn_dual")||getenv("ER701_NETWORK_APN_DUAL")) {
      snprintf(reported,sizeof(reported),"%.70s.mnc020.mcc234.gprs",state.apn);return reported;
    }
    if(is("invalid_operator_suffix")){snprintf(reported,sizeof(reported),"%.70s.mncX20.mcc234.gprs",state.apn);return reported;}
    return state.apn;
  }
  if(t==MIPC_DATA_GET_CALL_CNF_T_INTERFACE_ID)return number(m,2,4,n);
  if(t==MIPC_DATA_GET_CALL_CNF_T_PDP_TYPE)return number(m,(is("network_apn_dual")||getenv("ER701_NETWORK_APN_DUAL"))?3:is("ipv6_only")?2:family(),1,n);
  if(family()==2||family()==3){
    if(t==MIPC_DATA_GET_CALL_CNF_T_V6_COUNT||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT)return number(m,1,1,n);
    if(t==MIPC_DATA_GET_CALL_CNF_T_V6_0||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V6_0){
      static const uint8_t address[16]={0x20,1,0xd,0xb8,0,0,0,0,0,0,0,0,0,0,0,2};
      *n=16;return (void*)address;
    }
    if(t==MIPC_DATA_GET_CALL_CNF_T_MTU_V6)return number(m,1500,4,n);
    if(family()==2&&(t==MIPC_DATA_GET_CALL_CNF_T_V4_COUNT||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT))return number(m,0,1,n);
  }
  if((is("network_apn_dual")||is("ipv6_only")||getenv("ER701_NETWORK_APN_DUAL"))&&
     (t==MIPC_DATA_GET_CALL_CNF_T_V6_COUNT||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT))return number(m,0,1,n);
  if(t==MIPC_DATA_GET_CALL_CNF_T_V4_COUNT||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT)return number(m,1,1,n);
  if(t==MIPC_DATA_GET_CALL_CNF_T_MTU_V4)return number(m,1500,4,n);
  if(t==MIPC_DATA_GET_CALL_CNF_T_V4_0||t==MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0){uint8_t ip[4]={10,0,0,(uint8_t)(state.epoch+1)};if(t==MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0){ip[0]=1;ip[1]=1;ip[2]=1;ip[3]=1;}memcpy(m->storage+1,ip,4);*n=4;return m->storage+1;}
  return NULL;
}
