#!/usr/bin/env python3
"""Execute actual native pwm-fan startup, reference and error handling without I/O."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
s = (a.tree/'drivers/hwmon/pwm-fan.c').read_text()
function = runpy.run_path(str(Path(__file__).with_name('source_tools.py')))['function']
assert '#define MAX_PWM 255' in s or '#define MAX_PWM\t255' in s
probe = function(s, 'pwm_fan_probe')
assert probe.index('ret = set_pwm(ctx, MAX_PWM);') < probe.index('hwmon_device_register')
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#define MAX_PWM 255
#define DIV_ROUND_UP(a,b) (((a)+(b)-1)/(b))
#define dev_err(...) ((void)0)
enum pwm_fan_enable_mode {pwm_off_reg_off,pwm_disable_reg_enable,pwm_enable_reg_enable,pwm_disable_reg_disable};
struct pwm_state {unsigned long period,duty_cycle;bool enabled;};
struct pwm_fan_ctx {void *dev,*pwm,*reg_en;struct pwm_state pwm_state;int enable_mode;bool regulator_enabled,enabled;unsigned long pwm_value;};
static unsigned applies,enables,disables,fail_apply;
static int enable_error,disable_error;
static char events[256];static unsigned event_count;
static void event(char value){assert(event_count<sizeof(events)-1);events[event_count++]=value;events[event_count]=0;}
static int regulator_enable(void *r){assert(r);enables++;event('E');return enable_error;}
static int regulator_disable(void *r){assert(r);disables++;event('D');return disable_error;}
static int pwm_apply_might_sleep(void *p,struct pwm_state *state){assert(p&&state->period==1000000);applies++;event(state->enabled?'P':'C');return applies==fail_apply?-EIO:0;}
''' + '\n'.join(function(s, name) for name in
               ('pwm_fan_enable_mode_2_state', 'pwm_fan_switch_power',
                'pwm_fan_power_on', 'pwm_fan_power_off', '__set_pwm', 'pwm_fan_cleanup')) + r'''
static struct pwm_fan_ctx reset(void){
 applies=enables=disables=fail_apply=event_count=0;events[0]=0;enable_error=disable_error=0;
 return (struct pwm_fan_ctx){.dev=(void *)1,.pwm=(void *)2,.reg_en=(void *)3,
   .pwm_state={.period=1000000},.enable_mode=pwm_disable_reg_enable,.pwm_value=17};
}
int main(void){
 for(unsigned scenario=0;scenario<7;scenario++){
  struct pwm_fan_ctx ctx=reset();
  switch(scenario){case 1:fail_apply=1;break;case 2:enable_error=-ENXIO;break;
   case 3:fail_apply=2;break;case 4:fail_apply=2;disable_error=-EBUSY;break;
   case 5:ctx.reg_en=0;break;case 6:ctx.regulator_enabled=true;break;}
  int ret=__set_pwm(&ctx,MAX_PWM);
  if(scenario>=1&&scenario<=4){
   assert(ret==(scenario==2?-ENXIO:-EIO));assert(!ctx.enabled&&ctx.pwm_value==17);
   assert(ctx.regulator_enabled==(scenario==4));
   assert(!strcmp(events,scenario==1?"C":scenario==2?"CE":"CEPD"));
  }else{
   assert(!ret&&ctx.enabled&&ctx.pwm_value==255&&ctx.pwm_state.duty_cycle==999999);
   assert(!strcmp(events,scenario==0?"CEP":"CP"));
   unsigned references=enables;
   for(unsigned n=1;n<64;n++){event_count=0;events[0]=0;assert(!__set_pwm(&ctx,255));assert(enables==references&&!strcmp(events,"P"));}
   event_count=0;events[0]=0;pwm_fan_cleanup(&ctx);
   assert(!ctx.enabled&&!ctx.regulator_enabled&&!ctx.pwm_state.enabled&&!ctx.pwm_state.duty_cycle);
   assert(!strcmp(events,scenario==5?"C":"CD"));
  }
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/'fan.c'; src.write_text(code)
    exe = Path(tmp)/'fan'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('PASS: actual native fan MAX_PWM startup, regulator/PWM ordering, 189 repeated updates, cleanup and four injected errors; ASan/UBSan; no physical actuation')
