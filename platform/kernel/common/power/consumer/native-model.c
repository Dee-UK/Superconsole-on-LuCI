/* Owned runtime-PM boundary model. No electrical or scheduling qualification. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define EPROBE_DEFER 517
struct device { void *pm_domain; int enabled, refs, enables, disables, resumes, puts, warnings; };
struct platform_device { struct device dev; };
int resume_result, release_result;
void pm_runtime_enable(struct device *d) { assert(!d->enabled); d->enabled=1; d->enables++; }
void pm_runtime_disable(struct device *d) { assert(d->enabled); d->enabled=0; d->disables++; }
int pm_runtime_resume_and_get(struct device *d) {
    assert(d->enabled); d->resumes++;
    if (resume_result < 0) return resume_result;
    d->refs++; return 0; /* Standard API normalizes successful positive resume. */
}
int pm_runtime_put_sync(struct device *d) {
    assert(d->enabled && d->refs == 1); d->refs--; d->puts++; return release_result;
}
void dev_warn(struct device *d, const char *fmt, int err) {
    assert(strstr(fmt, "%d") && err == release_result && err < 0); d->warnings++;
}
@@NATIVE@@
int main(void) {
    unsigned cases=0;
    struct platform_device p={0};
    assert(bring_up_probe(&p)==-EPROBE_DEFER);
    assert(!p.dev.enables && !p.dev.resumes && !p.dev.disables); cases++;
    int results[]={-EPROBE_DEFER,-EIO,-ETIMEDOUT,-EINVAL,0,1};
    int releases[]={0,1,-EIO,-ETIMEDOUT};
    for (unsigned i=0;i<sizeof(results)/sizeof(results[0]);i++)
        for (unsigned j=0;j<sizeof(releases)/sizeof(releases[0]);j++) {
            p=(struct platform_device){0}; p.dev.pm_domain=&p;
            for (int repeat=1;repeat<=10;repeat++) {
                resume_result=results[i]; release_result=releases[j];
                int ret=bring_up_probe(&p);
                if (resume_result<0) {
                    assert(ret==resume_result && !p.dev.refs && !p.dev.enabled);
                    assert(!p.dev.puts && !p.dev.warnings);
                } else {
                    assert(ret==0 && p.dev.refs==1 && p.dev.enabled);
                    assert(p.dev.puts==repeat-1);
                    bring_up_remove(&p);
                    assert(!p.dev.refs && !p.dev.enabled && p.dev.puts==repeat);
                    assert(p.dev.warnings==(release_result<0 ? repeat : 0));
                }
                assert(p.dev.enables==repeat && p.dev.disables==repeat && p.dev.resumes==repeat);
                cases++;
            }
        }
    printf("PASS %u native power consumer cases; errno/defer, lifetime hold, retry and detach balance\n",cases);
    return 0;
}
