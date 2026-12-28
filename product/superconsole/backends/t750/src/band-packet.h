/* Getter selector 0/1 is not a setter RAT: vendor sample uses 1=LTE, 2=NR. */
#include <string.h>
static int write_band_changes(int (*setter)(void *),const unsigned char *from,const unsigned char *to){
 for(unsigned rat=0;rat<2;rat++){
  unsigned offset=rat?40:8,length=rat?128:32;
  if(memcmp(from+offset,to+offset,length)){
   unsigned char packet[168];memcpy(packet,to,sizeof(packet));memset(packet,0,4);packet[0]=(unsigned char)(rat+1);
   int code=setter(packet);if(code)return code;
  }
 }
 return 0;
}
