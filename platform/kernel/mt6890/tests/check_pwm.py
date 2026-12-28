#!/usr/bin/env python3
"""Execute native PWM configuration with controlled clocks/register IO."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile
h=runpy.run_path(str(Path(__file__).with_name('source_tools.py')))
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
s=(a.tree/'drivers/pwm/pwm-mediatek.c').read_text()
assert '.compatible = "mediatek,mt68xx-pwm", .data = &mt6890_pwm_data' in s
assert '.num_pwms = 7,' in s and '.reg_offset = mtk_pwm_reg_offset_v1,' in s
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
typedef uint32_t u32;typedef uint64_t u64;
#define NSEC_PER_SEC 1000000000ULL
#define PWM_CLK_DIV_MAX 7
#define PWMDWIDTH 0x2c
#define PWMTHRES 0x30
#define PWM45DWIDTH_FIXUP 0x30
#define PWM45THRES_FIXUP 0x34
#define PWM_CK_26M_SEL 0x210
#define PWMCON 0
#define BIT(n) (1U<<(n))
#define do_div(n,b) ((n)/=(b))
#define DIV_ROUND_CLOSEST_ULL(n,d) (((n)+(d)/2)/(d))
#define dev_err(...) ((void)0)
struct soc {bool has_ck_26m_sel,pwm45_fixup;};
struct pwm_mediatek_chip {struct soc *soc;void *regs;void *clk_pwms[7];};
struct pwm_chip {struct pwm_mediatek_chip *pc;};struct pwm_device {unsigned hwpwm;};
static int clocks,fail,writes,enabled;static unsigned long rate=26000000;static u32 values[0x40];
static struct pwm_mediatek_chip *to_pwm_mediatek_chip(struct pwm_chip *c){return c->pc;}
static int pwm_mediatek_clk_enable(struct pwm_chip *c,struct pwm_device *p){(void)c;(void)p;if(fail)return -EIO;clocks++;return 0;}
static void pwm_mediatek_clk_disable(struct pwm_chip *c,struct pwm_device *p){(void)c;(void)p;assert(clocks>0);clocks--;}
static unsigned long clk_get_rate(void *p){(void)p;return rate;}
static void writel(u32 v,void *p){(void)v;(void)p;assert(0);}
static void pwm_mediatek_writel(struct pwm_mediatek_chip *c,unsigned channel,unsigned reg,u32 v){(void)c;assert(channel<7 && reg<0x40);values[reg]=v;writes++;}
static void pwm_mediatek_enable(struct pwm_chip *c,struct pwm_device *p){(void)c;(void)p;enabled=1;}
static void pwm_mediatek_disable(struct pwm_chip *c,struct pwm_device *p){(void)c;(void)p;enabled=0;}
'''
code+=h['function'](s,'pwm_mediatek_config')
code+=r'''
int main(void){
 struct soc soc={0};struct pwm_mediatek_chip pc={.soc=&soc};struct pwm_chip chip={.pc=&pc};struct pwm_device pwm={0};
 int duty[]={0,300000,600000,1000000};
 for(unsigned ch=0;ch<7;ch++)for(unsigned d=0;d<4;d++){
  pwm.hwpwm=ch;writes=enabled=0;
  assert(pwm_mediatek_config(&chip,&pwm,duty[d],1000000)==0);assert(clocks==0);
  assert(values[PWMCON]==(BIT(15)|2));assert(values[PWMDWIDTH]==6499);
  assert(enabled==(d!=0));assert(writes==(d?3:2));
 }
 writes=0;rate=0;assert(pwm_mediatek_config(&chip,&pwm,0,1000000)==-EINVAL);assert(clocks==0 && writes==0);
 rate=26000000;assert(pwm_mediatek_config(&chip,&pwm,0,1)==-EINVAL);assert(clocks==0 && writes==0);
 assert(pwm_mediatek_config(&chip,&pwm,0,1000000000)==-EINVAL);assert(clocks==0 && writes==0);
 fail=1;assert(pwm_mediatek_config(&chip,&pwm,0,1000000)==-EIO);assert(clocks==0 && writes==0);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as t:
 f=Path(t)/'pwm.c';f.write_text(code);exe=Path(t)/'pwm'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
print('PASS: 28 channel/duty cases; zero clock, tiny/oversized period, clock failure; balanced references')
