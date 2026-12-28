#!/usr/bin/env python3
"""Exercise the actual controller encoder, serial state machine and driver callbacks."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[4]
function=runpy.run_path(str(BASE.parents[2]/'mt6890/tests/source_tools.py'))['function']
facts=json.loads((ROOT/'qualification/kernel/evidence/y5-display-patterns.json').read_text())
header=(BASE/'protocol.h').read_text()
driver=(BASE/'tm1646-gpio.c').read_text()
start=driver.index('struct tm1646 {');end=driver.index('\n};',start)+3
structure=driver[start:end]
names=['tm1646_data','tm1646_clock','tm1646_delay','tm1646_update_work','tm1646_message_update',
       'tm1646_brightness_set','tm1646_begin_stop','tm1646_stop','tm1646_linedisp_release']
bodies='\n'.join(function(driver,n) for n in names)
array=lambda v:','.join(str(n) for n in v)
constants='static const u8 board_map[]={'+array(facts['titanmec,segment-mapping'])+'};\n'
constants+='static const u16 tens[]={'+array(facts['stock-word-patterns']['tens'])+'};\n'
constants+='static const u16 units[]={'+array(facts['stock-word-patterns']['units'])+'};\n'
constants+='static const u8 font[]={'+array(facts['canonical-seg7-digit-patterns'])+'};\n'
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
#include "protocol.h"
''' + constants + r'''
struct trace {int data,clock;bool active;unsigned int bits,value,npackets,counts[16];u8 packets[16][40];unsigned int calls,fail_at,delays;};
static struct trace wire;
static unsigned int cases;
static void (*inject)(void);
static int line(void *ctx,bool high,bool clock){
 struct trace *t=ctx;
 t->calls++;
 if(t->fail_at==t->calls)return -5;
 if(inject){void(*f)(void)=inject;inject=NULL;f();}
 if(clock){if(!t->clock&&high&&t->active){t->value|=t->data<<t->bits;t->bits++;
  if(t->bits==8){assert(t->npackets<16&&t->counts[t->npackets]<40);t->packets[t->npackets][t->counts[t->npackets]++]=t->value;t->bits=t->value=0;}}
  t->clock=high;
 }else{if(t->clock&&t->data&&!high){t->active=true;t->bits=t->value=0;}
  if(t->clock&&!t->data&&high&&t->active){t->active=false;t->npackets++;assert(t->npackets<16);t->bits=t->value=0;}
  t->data=high;
 }
 return 0;
}
static int data(void*c,bool h){return line(c,h,false);}
static int clock(void*c,bool h){return line(c,h,true);}
static void delay(void*c){((struct trace*)c)->delays++;}
static void reset(void){memset(&wire,0,sizeof(wire));wire.data=wire.clock=1;inject=NULL;}
static struct tm1646_bus bus={data,clock,delay,&wire};
static void packets(const u8 frame[TM1646_RAM_BYTES],unsigned int brightness,unsigned int offset){
 assert(wire.npackets>=offset+3);
 assert(wire.counts[offset]==17&&wire.packets[offset][0]==0xc0);
 assert(!memcmp(wire.packets[offset]+1,frame,16));
 assert(wire.counts[offset+1]==3&&wire.packets[offset+1][0]==0xd0);
 assert(!memcmp(wire.packets[offset+1]+1,frame+16,2));
 assert(wire.counts[offset+2]==1&&wire.packets[offset+2][0]==(brightness?0x88|(brightness-1):0x80));
}
/* Driver concurrency model: execute real callbacks with IRQ/work/GPIO shims.
 * Native compiler gates separately verify all actual kernel types and APIs.
 */
typedef unsigned int spinlock_t;
struct work_struct {int marker;};struct device {int marker;};struct gpio_desc {bool clock;};
struct seg7_conversion_map {u8 table[128];};
struct linedisp_map {union {struct seg7_conversion_map seg7;} map;};
struct linedisp {struct linedisp_map *map;char *buf;};
enum led_brightness {LED_OFF=0,LED_FULL=255};struct led_classdev {int marker;};
static unsigned int locked,queued,cancels;static bool running;
static void *system_long_wq=(void*)1;
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define spin_lock_irqsave(lock,flags) do{(void)(lock);flags=0;assert(!locked);locked++;}while(0)
#define spin_unlock_irqrestore(lock,flags) do{(void)(lock);(void)(flags);assert(locked==1);locked--;}while(0)
static void queue_work(void*q,struct work_struct*w){assert(q&&w&&locked==1);queued++;}
static void cancel_work_sync(struct work_struct*w){assert(w&&!locked&&!running);cancels++;queued=0;}
static void cond_resched(void){assert(!locked);}
static void usleep_range(unsigned int a,unsigned int b){assert(!locked&&a>=2&&b>=a);wire.delays++;}
static void gpiod_set_value_cansleep(struct gpio_desc*g,bool high){assert(!locked);assert(!line(&wire,high,g->clock));}
static int map_to_seg7(struct seg7_conversion_map*m,unsigned char c){return c<128?m->table[c]:-1;}
static void linedisp_unregister(struct linedisp*d){d->map=(void*)1;d->buf=(void*)1;}
#define dev_err_ratelimited(dev,fmt,ret) do{(void)(dev);(void)(fmt);assert(!(ret));}while(0)
''' + structure + '\n'+bodies+r'''
static struct tm1646 *current;
static char message[2];
static void change_during_io(void){assert(!locked);message[0]='4';message[1]='2';tm1646_message_update(&current->linedisp);tm1646_brightness_set(&current->brightness_led,1);}
static void stop_during_io(void){assert(!locked);tm1646_begin_stop(current);}
static void driver_frame(struct tm1646*d){assert(queued&&!running);queued=0;running=true;tm1646_update_work(&d->work);running=false;}
int main(void){
 u8 frame[TM1646_RAM_BYTES],glyphs[TM1646_MAX_DIGITS]={0},map[TM1646_MAX_DIGITS*TM1646_SEGMENTS];
 for(unsigned int n=0;n<100;n++){
  glyphs[0]=font[n/10];glyphs[1]=font[n%10];assert(!tm1646_encode(glyphs,2,board_map,frame));
  u16 word=tens[n/10]|units[n%10];
  for(unsigned int i=0;i<4;i++){unsigned int nib=(word>>(12-i*4))&15;u8 expected=0;
   for(unsigned int b=0;b<4;b++){expected|=((nib>>(3-b))&1)<<b;}
   assert(frame[i]==expected);
  }
  for(unsigned int i=4;i<TM1646_RAM_BYTES;i++){assert(!frame[i]);}
  reset();assert(!tm1646_write(&bus,frame,5));assert(wire.npackets==3);packets(frame,5,0);assert(wire.data&&wire.clock);cases++;
 }
 for(unsigned int slot=0;slot<TM1646_RAM_BYTES*8;slot++){
  map[0]=slot;unsigned int j=1;
  for(unsigned int bit=0;j<7;bit++){if(bit!=slot){map[j++]=bit;}}
  glyphs[0]=1;assert(!tm1646_encode(glyphs,1,map,frame));
  for(unsigned int b=0;b<TM1646_RAM_BYTES;b++){assert(frame[b]==(b==slot/8?(1U<<(slot%8)):0));}
  cases++;
 }
 for(unsigned int i=0;i<sizeof(map);i++){map[i]=i;}
 memset(glyphs,0x7f,sizeof(glyphs));assert(!tm1646_encode(glyphs,TM1646_MAX_DIGITS,map,frame));
 for(unsigned int i=0;i<sizeof(map);i++){assert(frame[i/8]&(1U<<(i%8)));}
 map[1]=map[0];memset(frame,0xa5,sizeof(frame));assert(tm1646_encode(glyphs,TM1646_MAX_DIGITS,map,frame)<0);
 for(unsigned int i=0;i<sizeof(frame);i++){assert(!frame[i]);}
 map[1]=1;map[6]=144;assert(tm1646_encode(glyphs,1,map,frame)<0);
 assert(tm1646_encode(glyphs,0,map,frame)<0);assert(tm1646_encode(glyphs,TM1646_MAX_DIGITS+1,map,frame)<0);
 for(unsigned int b=0;b<=8;b++){reset();assert(!tm1646_write(&bus,frame,b));packets(frame,b,0);cases++;}
 reset();assert(tm1646_write(&bus,frame,9)<0&&!wire.calls);assert(tm1646_write(NULL,frame,1)<0);
 reset();assert(!tm1646_write(&bus,frame,5));unsigned int calls=wire.calls;
 for(unsigned int fail=1;fail<=calls;fail++){
  reset();wire.fail_at=fail;assert(tm1646_write(&bus,frame,5)==-5);assert(wire.clock&&wire.data);cases++;
 }
 struct linedisp_map fontmap={0};for(unsigned int i=0;i<10;i++){fontmap.map.seg7.table['0'+i]=font[i];}
 struct gpio_desc dg={.clock=false},cg={.clock=true};struct tm1646 display={.data=&dg,.clock=&cg,.digits=2,.brightness=5};
 memcpy(display.mapping,board_map,sizeof(board_map));display.linedisp.map=&fontmap;display.linedisp.buf=message;
 display.bus=(struct tm1646_bus){tm1646_data,tm1646_clock,tm1646_delay,&display};current=&display;
 message[0]='5';message[1]='0';reset();tm1646_message_update(&display.linedisp);assert(!wire.calls&&queued);
 inject=change_during_io;driver_frame(&display);assert(!locked&&wire.npackets==6);
 glyphs[0]=font[4];glyphs[1]=font[2];assert(!tm1646_encode(glyphs,2,board_map,frame));packets(frame,1,3);
 /* Queued rerun after a concurrent update is safe and repeats latest state. */
 driver_frame(&display);assert(!locked);cases++;
 unsigned int generation=display.generation;
 tm1646_brightness_set(&display.brightness_led,(enum led_brightness)-1);
 tm1646_brightness_set(&display.brightness_led,LED_FULL);
 assert(display.generation==generation&&!queued);cases++;
 message[0]=(char)0x80;message[1]=' ';reset();tm1646_message_update(&display.linedisp);driver_frame(&display);
 memset(frame,0,sizeof(frame));packets(frame,1,0);cases++;
 reset();tm1646_message_update(&display.linedisp);inject=stop_during_io;driver_frame(&display);assert(wire.npackets==3&&display.stopping);cases++;
 tm1646_linedisp_release(&display);queued=0;unsigned int before=wire.calls;tm1646_message_update(&display.linedisp);tm1646_brightness_set(&display.brightness_led,8);assert(!queued&&wire.calls==before);cases++;
 reset();tm1646_stop(&display);memset(frame,0,sizeof(frame));packets(frame,0,0);assert(cancels==1&&wire.clock&&wire.data);cases++;
 /* Producers stay gated even with framework-owned buffers already gone. */
 before=wire.calls;tm1646_message_update(&display.linedisp);tm1646_brightness_set(&display.brightness_led,(enum led_brightness)-1);assert(wire.calls==before&&!queued);cases++;
 printf("PASS: %u cases; 100 preserved glyph patterns, 144 RAM bits, 18-byte initialization/16-byte packet limit, brightness, every GPIO error, real callback generation/stop/teardown; ASan/UBSan; no hardware access\n",cases);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);linux=root/'linux';linux.mkdir()
    (linux/'types.h').write_text('#include <stdbool.h>\n#include <stdint.h>\ntypedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;\n')
    (linux/'string.h').write_text('#include <string.h>\n')
    (linux/'errno.h').write_text('#define EINVAL 22\n#define ERANGE 34\n')
    (root/'protocol.h').write_text(header);(root/'test.c').write_text(code)
    cmd=[os.environ.get('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(root),str(root/'test.c'),'-o',str(root/'test')]
    subprocess.run(cmd,check=True);subprocess.run([str(root/'test')],check=True)
