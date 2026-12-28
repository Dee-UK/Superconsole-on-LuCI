/* Fixed, read-only ER701 radio commands over the existing modem transport. */
#include "observer.h"
#include <dlfcn.h>
#ifndef ER701_RADIO_LIBRARY
#define ER701_RADIO_LIBRARY "/usr/lib/libmipc_msg.so"
#endif
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void expired(int sig) { (void)sig; _exit(124); }
int main(int argc, char **argv) {
  if (argc != 2) return 64;
  const char *command = NULL;
  const char *names[] = {"serving", "carriers", "paths", "operator", "channels", "observe_lte_rate", "observe_nr_rate", "observe_rlc", "observe_grants", "observe_lte_rach", "observe_nr_rach", "observe_lte_handover", "observe_nr_handover", "observe_lte_rrc", "observe_nr_rrc", "observe_scg", "observe_lte_bler", "observe_nr_bler", NULL};
  const char *commands[] = {"AT+GTCCINFO?", "AT+EDMFAPP=6,4", "AT+EDMFAPP=6,9", "AT+COPS?", "", "AT+EDMFAPP=6,11,7", "AT+EDMFAPP=6,11,11", "AT+EDMFAPP=6,23", "AT+EDMFAPP=6,22", "AT+EDMFAPP=6,14,7", "AT+EDMFAPP=6,14,11", "AT+EDMFAPP=6,15,7", "AT+EDMFAPP=6,15,11", "AT+EDMFAPP=6,16,7", "AT+EDMFAPP=6,16,11", "AT+EDMFAPP=6,17", "AT+EDMFAPP=6,18", "AT+EDMFAPP=6,12"};
  for (int i=0; names[i]; i++) if (!strcmp(names[i],argv[1])) command=commands[i];
  if (!command) return 64;
  signal(SIGALRM, expired); alarm(5);
  int output=dup(STDOUT_FILENO); if(output<0 || dup2(STDERR_FILENO,STDOUT_FILENO)<0) return 70;
  struct sc_api api={0};
  void *lib=dlopen(ER701_RADIO_LIBRARY, RTLD_NOW|RTLD_LOCAL); if(!lib) return 71;
#define LOAD(name) do { void *p=dlsym(lib,#name); if(!p) return 71; memcpy(&api.name,&p,sizeof(p)); } while(0);
  SC_MIPC_FUNCTIONS(LOAD)
#undef LOAD
  if(api.mipc_init("atci")) return 72;
  api.mipc_msg_set_timeout_once(2000);
  int serving=!strcmp(argv[1],"serving"),channels=!strcmp(argv[1],"channels");
  mipc_msg_t *q=api.mipc_msg_init(serving?MIPC_NW_GET_PS_REQ:channels?MIPC_NW_GET_CELL_BAND_BANDWIDTH_REQ:MIPC_SYS_AT_REQ,MIPC_MSG_PS0);
  if(!q) return 73;
  if(!serving && !channels && api.mipc_msg_add_tlv(q,MIPC_SYS_AT_REQ_T_ATCMD,strlen(command),command)!=MIPC_MSG_API_RESULT_SUCCESS) return 73;
  mipc_msg_t *r=api.mipc_msg_sync_timeout(q);api.mipc_msg_deinit(q);
  uint16_t result_n=0; uint32_t result=~0u;
  const void *result_p=r ? api.mipc_msg_get_val_ptr(r,MIPC_T_RESULT,&result_n) : NULL;
  if(!result_p || result_n!=4) return 74;
  memcpy(&result,result_p,4);if(result!=MIPC_RESULT_SUCCESS)return 74;
  if(channels) {
    __typeof__(&mipc_msg_get_idx_ptr) get_index;void *symbol=dlsym(lib,"mipc_msg_get_idx_ptr");if(!symbol)return 71;memcpy(&get_index,&symbol,sizeof(symbol));
    const uint16_t counts[]={MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_LTE_DL_SERVING_CELL_COUNT,MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_NR_DL_SERVING_CELL_COUNT};
    const uint16_t lists[]={MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_LTE_DL_SERVING_CELL_LIST,MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_NR_DL_SERVING_CELL_LIST};
    int seen=0,total=0;
    for(int family=0;family<2;family++) {
      uint16_t length=0;const unsigned char *count=api.mipc_msg_get_val_ptr(r,counts[family],&length);if(!count && !length)continue;
      if(!count || length!=1 || *count>32)return 75;
      seen=1;
      for(unsigned i=0;i<*count;i++) {
        const void *value=get_index(r,lists[family],i,&length);if(!value || length!=sizeof(mipc_nw_lte_nr_ca_info_struct4))return 75;
        mipc_nw_lte_nr_ca_info_struct4 c;memcpy(&c,value,sizeof(c));
        dprintf(output,"CHANNEL\t%s\t%u\t%u\t%u\t%u\t%u\t%u\n",family?"NR":"LTE",c.cell_index,c.cell_state,c.cell_band,c.cc_pci,c.cc_arfcn,c.cell_bandwidth);total++;
      }
    }
    if(!seen)return 75;
    dprintf(output,"DONE\t%d\n",total);api.mipc_msg_deinit(r);api.mipc_deinit();close(output);return 0;
  }
  if(serving) {
    uint16_t width=0;const void *v=api.mipc_msg_get_val_ptr(r,MIPC_NW_GET_PS_CNF_T_REG_INFO,&width);
    if(!v || width!=sizeof(mipc_nw_ps_reg_info_struct4))return 75;
    mipc_nw_ps_reg_info_struct4 info;memcpy(&info,v,sizeof(info));
    dprintf(output,"{\"registration\":%u,\"rat\":%u,\"cell_id\":%llu,\"tac\":%u}\n",info.stat,info.rat,(unsigned long long)info.cell_id,info.lac_tac);
    api.mipc_msg_deinit(r);api.mipc_deinit();return 0;
  }
  uint16_t n=0; const unsigned char *p=api.mipc_msg_get_val_ptr(r,MIPC_SYS_AT_CNF_T_ATCMD,&n);
  if(!p || !n || n>16384) return 75;
  size_t length=n;while(length && p[length-1]==0)length--;
  for(size_t i=0;i<length;i++) if(!p[i] || (p[i]<32 && p[i]!='\r' && p[i]!='\n' && p[i]!='\t') || p[i]>126)return 75;
  if(write(output,p,length)!=(ssize_t)length) return 76;
  api.mipc_msg_deinit(r);api.mipc_deinit();dlclose(lib);close(output);return 0;
}
