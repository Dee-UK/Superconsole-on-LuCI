/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual driver callbacks; PWM power/application and device PM are modeled. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#define MAX_PWM 255
#define IS_ENABLED(x) CONFIG_SC_THERMAL_CDEV_FAILSAFE
#define dev_err(...) ((void)0)
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL %d\n",__LINE__); exit(1); } } while (0)
struct thermal_cooling_device { void *devdata; };
struct pwm_fan_ctx {
	struct thermal_cooling_device *cdev;
	unsigned int pwm_value,pwm_fan_state,pwm_fan_max_state,*pwm_fan_cooling_levels;
	bool enabled;
	int error,calls;
};
struct device { struct pwm_fan_ctx *data; };
static void *dev_get_drvdata(struct device *dev) { return dev->data; }
static int set_pwm(struct pwm_fan_ctx *ctx,unsigned long value)
{
	ctx->calls++;
	if (ctx->error) return ctx->error;
	ctx->enabled=value!=0;ctx->pwm_value=value;return 0;
}
/* NATIVE */
int main(void)
{
	unsigned int levels[5],cases=0;
	const int errors[]={0,-37,37};
	for (unsigned int maximum=0;maximum<5;maximum++) {
		for (unsigned int i=0;i<=maximum;i++) levels[i]=MAX_PWM*(i+1)/(maximum+1);
		for (unsigned int state=0;state<=maximum;state++)
			for (unsigned int enabled=0;enabled<2;enabled++)
				for (unsigned int present=0;present<2;present++)
					for (unsigned int fault=0;fault<3;fault++) {
						struct pwm_fan_ctx ctx={.pwm_value=levels[state],.pwm_fan_state=state,
							.pwm_fan_max_state=maximum,.pwm_fan_cooling_levels=levels,.enabled=enabled,.error=errors[fault]};
						struct thermal_cooling_device cdev={&ctx};struct device dev={&ctx};
						ctx.cdev=present ? &cdev : NULL;
						bool native=IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE) && present;
						bool noop=native && enabled && state==maximum;
						int expected=noop ? 0 : errors[fault];
						CHECK(pwm_fan_resume(&dev)==expected);CHECK(ctx.calls==!noop);
						if (!expected) {
							CHECK(ctx.enabled);
							CHECK(ctx.pwm_value==(native ? MAX_PWM : levels[state]));
							CHECK(ctx.pwm_fan_state==(native ? maximum : state));
						} else { CHECK(ctx.enabled==!!enabled);CHECK(ctx.pwm_fan_state==state); }
						/* After a failed resume or another suspend, a cached MAX
						 * must still reapply power on the next native request. */
						ctx.enabled=false;ctx.error=0;ctx.calls=0;
						CHECK(!pwm_fan_set_cur_state(&cdev,ctx.pwm_fan_state));
						CHECK(ctx.enabled && ctx.calls==1);cases++;
					}
	}
	printf("PASS PWM_RESUME %u cases; actual native callbacks with PWM/PM boundaries modeled\n",cases);
	return 0;
}
