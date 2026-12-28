/* Pinned Y5 RIL 380-byte read result, not the callback record. The RIL ALL
 * branch returns indexes at 4; the single-result branch also sets index at 2.
 * This SDK does not expose STATUS_UNCHANGE: modem read flags may change.
 * No delete/ack/configuration function is used. Default 3GPP storage only. */
static unsigned u16(const unsigned char *p){uint16_t v;memcpy(&v,p,2);return v;}
static int backlog(FILE *out,int(*counts)(void*),int(*readpdu)(const void*,void*),void(*drain)(FILE*)){
 uint16_t before[2]={0},after[2]={0};_Alignas(8) unsigned char request[8]={0},result[4096]={0};
 /* Server's fixed result has 188 index slots. Refuse larger stores before ALL. */
 if(counts(before)||before[0]==0||before[0]>188||before[1]>before[0])return 0;
 fprintf(out,"{\"schema\":1,\"type\":\"backlog_start\",\"used\":%u,\"capacity\":%u}\n",before[1],before[0]);fflush(out);
 if(before[1]){
  if(readpdu(request,result))return 0;unsigned n=u16(result);if(n!=before[1]||n>188)return 0;
  uint16_t indexes[188];for(unsigned i=0;i<n;i++){indexes[i]=(uint16_t)u16(result+4+2*i);for(unsigned k=0;k<i;k++)if(indexes[k]==indexes[i])return 0;}
  for(unsigned i=0;i<n;i++){
   drain(out);memset(request,0,sizeof(request));memset(result,0,sizeof(result));uint32_t flag=1;memcpy(request,&flag,4);memcpy(request+4,&indexes[i],2);
   if(readpdu(request,result)||u16(result)!=1||u16(result+2)!=indexes[i]||u16(result+4)!=indexes[i]||!result[124])return 0;
   unsigned char record[268]={0};memcpy(record+4,&indexes[i],2);flag=6;memcpy(record+8,&flag,4);record[12]=result[124];memcpy(record+13,result+125,record[12]);emit(out,record);
  }
 }
 if(counts(after)||memcmp(before,after,sizeof(before)))return 0;
 drain(out);if(lost)return 0;fprintf(out,"{\"schema\":1,\"type\":\"backlog_complete\",\"used\":%u,\"capacity\":%u}\n",after[1],after[0]);fflush(out);return 1;
}
