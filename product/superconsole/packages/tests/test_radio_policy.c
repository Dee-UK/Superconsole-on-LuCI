/* Actual configuration transaction with synthetic SDK callbacks; no device access. */
#include <assert.h>
#include <stdio.h>
#include "../../backends/t750/src/radio-policy.h"
static struct radio_policy state;
static int calls,fail_at,ignore_at,second_fail;
static int event(void){calls++;return calls==fail_at||calls==second_fail;}
static int get_bands(void *p){if(event())return 7;memcpy(p,state.bands,168);return 0;}
static int get_mode(void *p){if(event())return 7;*(unsigned char*)p=state.mode;return 0;}
static int get_nr(void *p){if(event())return 7;memcpy(p,&state.nr,4);return 0;}
static int set_bands(void *p){
 unsigned char *b=p;unsigned offset=b[0]==1?8:40,length=b[0]==1?32:128;
 assert(b[0]==1||b[0]==2);int failed=event();
 if(calls!=ignore_at)memcpy(state.bands+offset,b+offset,length);
 return failed?7:0; /* Include a setter that changes state before reporting failure. */
}
static int set_mode(void *p){int failed=event();if(calls!=ignore_at)state.mode=*(unsigned char*)p;return failed?7:0;}
static int set_nr(void *p){int failed=event();if(calls!=ignore_at)memcpy(&state.nr,p,4);return failed?7:0;}
static const struct radio_policy_ops ops={get_bands,get_mode,get_nr,set_bands,set_mode,set_nr};
static void reset(struct radio_policy value,int fail,int ignored,int second){state=value;calls=0;fail_at=fail;ignore_at=ignored;second_fail=second;}
int main(void){
 struct radio_policy before={.mode=19,.nr=7},target={.mode=15,.nr=3};
 before.bands[8]=before.bands[40]=1;target.bands[8]=target.bands[40]=2;
 unsigned checks=0;
 reset(before,0,0,0);struct radio_policy_result r=radio_policy_apply(&ops,&before,&target);
 assert(r.verified&&!r.restore_attempted&&radio_policy_equal(&state,&target));checks++;
 for(int step=1;step<=7;step++){
  reset(before,step,0,0);r=radio_policy_apply(&ops,&before,&target);
  assert(!r.verified&&r.restore_attempted&&r.restore_verified&&radio_policy_equal(&state,&before));checks++;
 }
 for(int step=1;step<=4;step++){
  reset(before,0,step,0);r=radio_policy_apply(&ops,&before,&target);
  assert(!r.verified&&r.restore_attempted&&r.restore_verified&&radio_policy_equal(&state,&before));checks++;
 }
 reset(before,5,0,8);r=radio_policy_apply(&ops,&before,&target);
 assert(!r.verified&&r.restore_attempted&&!r.restore_verified);checks++;
 for(int policy=0;policy<=8;policy++){
  reset(before,0,0,0);state.nr=policy;struct radio_policy out={0};
  assert(radio_policy_read(&ops,&out)==radio_nr_valid(policy));checks++;
 }
 reset(before,0,0,0);r=radio_policy_apply(&ops,&before,&before);
 assert(r.verified&&!r.restore_attempted&&calls==3);checks++;
 printf("%u actual radio transaction/readback/rollback checks passed\n",checks);
}
