#!/usr/bin/env python3
"""Execute the actual retained timer IRQ handler; never contact hardware."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
recipe=runpy.run_path(str(BASE/'recipe/repair-timer-irq.py'))
raw=(a.tree/recipe['NAME']).read_bytes()
import hashlib
assert hashlib.sha256(raw).hexdigest()==recipe['AFTER']
handler=runpy.run_path(str(BASE/'tests/source_tools.py'))['function'](raw.decode(),'mtk_syst_handler')
prefix=r'''
#include <assert.h>
typedef int irqreturn_t;
#define IRQ_HANDLED 1
struct timer_of {unsigned ack,called;};
struct clock_event_device {void (*event_handler)(struct clock_event_device *);struct timer_of *context;};
static struct timer_of *to_timer_of(struct clock_event_device *event){return event->context;}
static void mtk_syst_ack_irq(struct timer_of *timer){timer->ack++;}
static void callback(struct clock_event_device *event){assert(event->context->ack==event->context->called+2);event->context->called++;}
'''
main=r'''
int main(void){
 for(unsigned n=0;n<64;n++){
  struct timer_of timer={0};struct clock_event_device event={.context=&timer};
  assert(mtk_syst_handler(n,&event)==IRQ_HANDLED);assert(timer.ack==1 && !timer.called);
  event.event_handler=callback;assert(mtk_syst_handler(n,&event)==IRQ_HANDLED);assert(timer.ack==2 && timer.called==1);
  event.event_handler=0;assert(mtk_syst_handler(n,&event)==IRQ_HANDLED);assert(timer.ack==3 && timer.called==1);
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
 src=Path(temp)/'timer.c';exe=Path(temp)/'timer';src.write_text(prefix+handler+main)
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(src),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
print('PASS: actual native timer IRQ; 192 NULL/live/removed-callback cases; acknowledgement ordering and IRQ result preserved; ASan/UBSan')
