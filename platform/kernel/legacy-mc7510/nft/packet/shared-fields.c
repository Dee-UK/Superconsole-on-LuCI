/* Offline, guarded execution of retained UKL instructions. No device or Linux
 * boot. Raw views below describe only the exercised members, not full structs.
 */
#include <stdint.h>
#include <stddef.h>
extern void *memcpy(void*,const void*,size_t);
extern void *memset(void*,int,size_t);
extern int memcmp(const void*,const void*,size_t);
extern void *dev_getbyhwaddr_rcu(const void*,unsigned short,const void*);
extern int ccmni_change_mtu(void*,int);
extern void __copy_skb_header(void*,const void*);
extern void skb_scrub_packet(void*,int);
extern unsigned int stock_mark_target(void*,const void*);
extern int stock_mark_match(void*,const void*);
extern unsigned int stock_classify_target(void*,const void*);
static void out(const char*s){volatile uint32_t*p=(void*)0x9000000;while(*s)*p=(unsigned char)*s++;}
static void finish(int bad){out(bad?"SHARED_FIELDS_FAIL\n":"SHARED_FIELDS_ALL_PASS\n");register uint64_t x0 __asm__("x0")=0x84000008;__asm__ volatile("hvc #0"::"r"(x0):"memory");for(;;)__asm__ volatile("wfe");}
static void ck_line(int ok,unsigned int line){if(!ok){char b[10];for(int i=7;i>=0;i--){b[i]="0123456789abcdef"[line&15];line>>=4;}b[8]='\n';b[9]=0;out(b);finish(1);}}
#define ck(x) ck_line(!!(x),__LINE__)
void fixture_exception(uint64_t a,uint64_t b,uint64_t c){(void)a;(void)b;(void)c;out("SHARED_FIELDS_EXCEPTION\n");finish(1);}
struct guarded {unsigned char before[32],body[2048],after[32];} __attribute__((aligned(16)));
static struct guarded net,dev1,dev2,src,dst;
static void reset(struct guarded*g){memset(g,0xa5,sizeof(*g));memset(g->body,0,sizeof(g->body));}
static void guard(struct guarded*g){for(int i=0;i<32;i++)ck(g->before[i]==0xa5&&g->after[i]==0xa5);}
static void ptr(void*p,unsigned int off,const void*v){*(uintptr_t*)((char*)p+off)=(uintptr_t)v;}
static void u32(void*p,unsigned int off,uint32_t v){memcpy((char*)p+off,&v,4);}
static uint32_t r32(void*p,unsigned int off){uint32_t v;memcpy(&v,(char*)p+off,4);return v;}
static void u16(void*p,unsigned int off,uint16_t v){memcpy((char*)p+off,&v,2);}
static void devices(void)
{
 unsigned char mac1[8]={2,1,2,3,4,5,6,7},mac2[8]={2,9,8,7,6,5,4,3};
 reset(&net);reset(&dev1);reset(&dev2);
 ptr(net.body,144,dev1.body+80);ptr(net.body,152,dev2.body+80);
 ptr(dev1.body,80,dev2.body+80);ptr(dev2.body,80,net.body+144);
 u16(dev1.body,564,1);u16(dev2.body,564,768);dev1.body[607]=6;dev2.body[607]=8;
 ptr(dev1.body,792,mac1);ptr(dev2.body,792,mac2);
 ck(dev_getbyhwaddr_rcu(net.body,1,mac1)==dev1.body);ck(dev_getbyhwaddr_rcu(net.body,768,mac2)==dev2.body);
 ck(!dev_getbyhwaddr_rcu(net.body,768,mac1));ck(!dev_getbyhwaddr_rcu(net.body,1,mac2));ck(!dev_getbyhwaddr_rcu(net.body,999,mac1));
 unsigned char query[8];memcpy(query,mac1,8);query[6]^=1;ck(dev_getbyhwaddr_rcu(net.body,1,query)==dev1.body);query[0]^=1;ck(!dev_getbyhwaddr_rcu(net.body,1,query));
 const int mtus[]={68,1280,1500,3000};for(unsigned int i=0;i<4;i++){ck(!ccmni_change_mtu(dev1.body,mtus[i]));ck(r32(dev1.body,552)==(uint32_t)mtus[i]);}
 ck(ccmni_change_mtu(dev1.body,3001)==-22&&r32(dev1.body,552)==3000);
 guard(&net);guard(&dev1);guard(&dev2);out("ACTUAL_UKL_DEVICE_TYPE_MAC_AND_MODEM_MTU_PASS\n");
}
static void marks(void)
{
 unsigned char par[32]={0},info[16]={0};ptr(par,8,info);
 const uint32_t values[]={0,0xffffffffU,0x1234ab78U},masks[]={0,0xffffffffU,0xff00U};
 for(unsigned int i=0;i<3;i++)for(unsigned int j=0;j<3;j++){
  reset(&src);u32(src.body,164,values[i]);u32(info,0,0x5500U);u32(info,4,masks[j]);
  ck(stock_mark_target(src.body,par)==0xffffffffU);uint32_t expected=(values[i]&~masks[j])^0x5500U;ck(r32(src.body,164)==expected);
  u32(info,0,expected&masks[j]);for(unsigned int inv=0;inv<2;inv++){info[8]=inv;ck(stock_mark_match(src.body,par)==!inv);}
  u32(info,0,(expected&masks[j])^1U);info[8]=0;ck(!stock_mark_match(src.body,par));
  u32(info,0,values[i]);ck(stock_classify_target(src.body,par)==0xffffffffU);ck(r32(src.body,140)==values[i]&&r32(src.body,164)==expected);guard(&src);
 }
 out("ACTUAL_UKL_PACKET_MARK_PRIORITY_MATCH_WRITE_PASS\n");
}
static void headers(void)
{
 for(unsigned int cross=0;cross<2;cross++){
  reset(&src);reset(&dst);ptr(src.body,16,dev1.body);u32(src.body,140,0x11223344);u32(src.body,144,17);u32(src.body,164,0x55667788);u16(src.body,176,0xdd86);
  *(uint64_t*)(src.body+32)=0x123456789abcdef0ULL;src.body[128]=0x6f;src.body[131]=6;
  __copy_skb_header(dst.body,src.body);
  ck(*(uintptr_t*)(dst.body+16)==(uintptr_t)dev1.body);ck(*(uint64_t*)(dst.body+32)==0x123456789abcdef0ULL);
  ck(!memcmp(src.body+128,dst.body+128,56));
  skb_scrub_packet(dst.body,cross);
  ck(r32(dst.body,144)==0&&dst.body[128]==0x60&&dst.body[131]==0);
  ck(r32(dst.body,140)==0x11223344&&*(uint16_t*)(dst.body+176)==0xdd86);
  ck(r32(dst.body,164)==(cross?0:0x55667788U));ck(*(uint64_t*)(dst.body+32)==(cross?0:0x123456789abcdef0ULL));
  ck(*(uintptr_t*)(dst.body+16)==(uintptr_t)dev1.body);
  for(unsigned int i=184;i<2048;i++)ck(dst.body[i]==0);
  guard(&src);guard(&dst);
 }
 out("ACTUAL_UKL_PACKET_HEADER_COPY_AND_SCRUB_PASS\n");
}
void fixture_main(void){devices();marks();headers();finish(0);}
