#include "observer.h"
#include <stdlib.h>
#include <string.h>
static mipc_msg_t request,reply;
static const char *at;
int32_t mipc_init(const char *name){return strcmp(name,"atci")?1:0;}
void mipc_deinit(void){}
mipc_msg_t *mipc_msg_init(uint16_t id,mipc_msg_sim_ps_id_enum ps){if(ps!=MIPC_MSG_PS0 || (id!=MIPC_SYS_AT_REQ && id!=MIPC_NW_GET_PS_REQ && id!=MIPC_NW_GET_CELL_BAND_BANDWIDTH_REQ && id!=1277))abort();memset(&request,0,sizeof(request));request.hdr.msg_id=id;return &request;}
void mipc_msg_deinit(mipc_msg_t *m){(void)m;}
mipc_msg_api_result_enum mipc_msg_add_tlv(mipc_msg_t *m,uint16_t type,uint16_t n,const void *v){
 if(m!=&request || type!=MIPC_SYS_AT_REQ_T_ATCMD)abort();at=v;
 const char *allowed[]={"AT+GTCCINFO?","AT+EDMFAPP=6,4","AT+EDMFAPP=6,9","AT+COPS?",NULL};int found=0;
 for(int i=0;allowed[i];i++)if(n==strlen(allowed[i])&&!memcmp(v,allowed[i],n))found=1;
 if(!found)abort();return MIPC_MSG_API_RESULT_SUCCESS;
}
void mipc_msg_set_timeout_once(uint32_t t){if(t!=2000)abort();}
mipc_msg_t *mipc_msg_sync_timeout(mipc_msg_t *m){if(m!=&request)abort();if(getenv("SC_NULL_REPLY"))return NULL;return &reply;}
void *mipc_msg_get_val_ptr(mipc_msg_t *m,uint16_t type,uint16_t *n){
 static uint32_t result;static char text[]="+GTCCINFO:\nOK\n";if(m!=&reply)abort();
 if(type==MIPC_T_RESULT){*n=getenv("SC_BAD_RESULT_WIDTH")?1:4;result=getenv("SC_MODEM_ERROR")?7:0;return &result;}
 if(type==MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_LTE_DL_SERVING_CELL_COUNT || type==MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_NR_DL_SERVING_CELL_COUNT){static uint8_t count;count=type==MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_LTE_DL_SERVING_CELL_COUNT?(getenv("SC_BAD_CHANNEL_COUNT")?33:1):0;*n=1;return &count;}
 if(type==MIPC_NW_GET_PS_CNF_T_REG_INFO){static mipc_nw_ps_reg_info_struct4 info;memset(&info,0,sizeof(info));info.stat=1;info.rat=7;info.cell_id=0xabcdef;info.lac_tac=0x1234;*n=sizeof(info);return &info;}
 if(type==MIPC_SYS_AT_CNF_T_ATCMD){if(!at)abort();*n=getenv("SC_OVERSIZE")?16385:sizeof(text)-1;return text;}
 *n=0;return NULL;
}
void *mipc_msg_get_idx_ptr(mipc_msg_t *m,uint16_t type,uint16_t i,uint16_t *n){
 if(type==MIPC_NW_GET_CELL_BAND_BANDWIDTH_CNF_T_LTE_DL_SERVING_CELL_LIST && i==0) {static mipc_nw_lte_nr_ca_info_struct4 cell;memset(&cell,0,sizeof(cell));cell.cell_band=7;cell.cc_pci=414;cell.cc_arfcn=2850;cell.cell_bandwidth=5;*n=getenv("SC_SHORT_RECORD")?sizeof(cell)-1:sizeof(cell);return &cell;}
 static unsigned char record[40];(void)m;if(type!=0x102||i){*n=0;return NULL;}
 memset(record,0,sizeof(record));memcpy(record,"LTE PCC",7);uint16_t loss=105,rank=2;int32_t rsrp=49,rsrq=24,snr=82,rssi=-75;
 memcpy(record+14,&loss,2);memcpy(record+16,&rank,2);memcpy(record+20,&rsrp,4);memcpy(record+24,&rsrq,4);memcpy(record+28,&snr,4);memcpy(record+32,&rssi,4);
 *n=getenv("SC_SHORT_RECORD")?39:40;return record;
}
