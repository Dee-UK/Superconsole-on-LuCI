#!/usr/bin/env python3
"""Execute the changed native MMC callbacks; contributed by the Y5 session."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
assert source.count('\t.runtime_vcore = true,') == 1
descriptor = source.split('static const struct mtk_mmc_compatible mt6880_compat = {', 1)[1].split('\n};', 1)[0]
assert '\t.runtime_vcore = true,' in descriptor
# Exercise the actual new admission branch independently of the unchanged
# property parsing/devres model. A declared request alone must not opt in an
# unqualified SoC descriptor or removable host.
begin = source.index('\tif (host->dev_comp->runtime_vcore &&')
end = source.index('\n\t}', begin) + len('\n\t}')
admission = source[begin:end]
admission_model = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint32_t u32;
#define MMC_CAP_NONREMOVABLE 4
struct regulator { int unused; };
struct compatible { bool runtime_vcore; };
struct mmc_host { unsigned caps; };
struct msdc_host {
    const struct compatible *dev_comp;
    struct regulator *runtime_vcore;
    u32 runtime_vcore_uv;
    struct mmc_host mmc;
};
static struct mmc_host *mmc_from_priv(struct msdc_host *host) { return &host->mmc; }
static void select_vote(struct msdc_host *host, struct regulator *vcore, u32 required) {
''' + admission + r'''
}
int main(void) {
    struct regulator regulator;
    for (unsigned compatible = 0; compatible < 2; compatible++) {
        struct compatible descriptor = { compatible };
        for (unsigned caps = 0; caps < 8; caps++) {
            struct msdc_host host = { .dev_comp = &descriptor, .mmc = { caps } };
            select_vote(&host, &regulator, 750000);
            bool selected = compatible && (caps & MMC_CAP_NONREMOVABLE);
            assert((host.runtime_vcore == &regulator) == selected);
            assert(host.runtime_vcore_uv == (selected ? 750000U : 0U));
        }
    }
}
'''
# The 6.18 driver also suspends and resumes the host software queue.
prefix = "static int " + ("__maybe_unused " if "static int __maybe_unused msdc_runtime_suspend(" in source else "")
start = source.index(prefix + "msdc_runtime_suspend(")
end = source.index(prefix + "msdc_suspend(", start)
has_hsq = "mmc_hsq_suspend(mmc)" in source[start:end]

model = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <limits.h>
#include <string.h>
#define __maybe_unused
struct device { int unused; };
struct regulator { int vote; };
struct mmc_host { int unused; };
struct msdc_host {
    struct regulator *runtime_vcore;
    unsigned int runtime_vcore_uv;
    void *pins_eint, *pinctrl, *pins_uhs;
    int irq;
    bool hsq_en;
};
static struct device dev;
static struct regulator regulator;
static struct mmc_host mmc;
static struct msdc_host host;
static int set_error, clock_error, release_error;
static char events[32];

static void event(char value) {
    size_t length = strlen(events);
    assert(length < sizeof(events) - 1);
    events[length] = value;
    events[length + 1] = 0;
}
static struct mmc_host *dev_get_drvdata(struct device *d) { assert(d == &dev); return &mmc; }
static struct msdc_host *mmc_priv(struct mmc_host *m) { assert(m == &mmc); return &host; }
static void msdc_save_reg(struct msdc_host *h) { assert(h == &host); event('s'); }
static void msdc_restore_reg(struct msdc_host *h) { assert(h == &host); event('r'); }
static void msdc_gate_clock(struct msdc_host *h) { assert(h == &host); event('g'); }
static int msdc_ungate_clock(struct msdc_host *h) {
    assert(h == &host && (!h->runtime_vcore || regulator.vote == 750000));
    event('u');
    return clock_error;
}
static int regulator_set_voltage(struct regulator *r, int vote, int max) {
    assert(r == &regulator && vote == 750000 && max == INT_MAX);
    event('v');
    if (set_error)
        return set_error;
    r->vote = vote;
    return 0;
}
static void msdc_release_vcore(void *r) {
    assert(r == &regulator && strlen(events) && events[strlen(events) - 1] == 'g');
    event('d');
    if (!release_error)
        regulator.vote = 0;
}
static bool sdio_irq_claimed(struct mmc_host *m) { assert(m == &mmc); return false; }
static void disable_irq(int irq) { (void)irq; assert(false); }
static void enable_irq(int irq) { (void)irq; assert(false); }
static void pinctrl_select_state(void *p, void *s) { (void)p; (void)s; assert(false); }
static void __msdc_enable_sdio_irq(struct msdc_host *h, int on) { (void)h; (void)on; assert(false); }
'''
if has_hsq:
    model += """
static void mmc_hsq_suspend(struct mmc_host *m) { assert(m == &mmc); event('q'); }
static void mmc_hsq_resume(struct mmc_host *m) { assert(m == &mmc); event('Q'); }
"""
tests = r'''
int main(void) {
    host.runtime_vcore_uv = 750000;
    assert(msdc_runtime_suspend(&dev) == 0 && !strcmp(events, "sg"));
    *events = 0;
    assert(msdc_runtime_resume(&dev) == 0 && !strcmp(events, "ur"));

    host.runtime_vcore = &regulator;
    regulator.vote = 750000;
    *events = 0;
    assert(msdc_runtime_suspend(&dev) == 0 && !strcmp(events, "sgd") && !regulator.vote);
    *events = 0;
    assert(msdc_runtime_resume(&dev) == 0 && !strcmp(events, "vur") && regulator.vote == 750000);

    release_error = -5;
    *events = 0;
    assert(msdc_runtime_suspend(&dev) == 0 && !strcmp(events, "sgd") && regulator.vote == 750000);
    release_error = 0;

    regulator.vote = 0;
    set_error = -5;
    *events = 0;
    assert(msdc_runtime_resume(&dev) == -5 && !strcmp(events, "v") && !regulator.vote);
    set_error = 0;

    clock_error = -110;
    *events = 0;
    assert(msdc_runtime_resume(&dev) == -110 && !strcmp(events, "vu") && regulator.vote == 750000);
}
'''
if has_hsq:
    tests = tests.rstrip().removesuffix("}") + """
    host.hsq_en = true;
    clock_error = 0;
    *events = 0;
    assert(msdc_runtime_suspend(&dev) == 0 && !strcmp(events, "qsgd"));
    *events = 0;
    assert(msdc_runtime_resume(&dev) == 0 && !strcmp(events, "vurQ"));
}
"""
with tempfile.TemporaryDirectory() as path:
    p = Path(path)
    (p / "test.c").write_text(model+source[start:end]+tests)
    subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    str(p / "test.c"), "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
    (p / "admission.c").write_text(admission_model)
    subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    str(p / "admission.c"), "-o", str(p / "admission")], check=True)
    subprocess.run([str(p / "admission")], check=True)
if has_hsq:
    print("PASS host software queue suspend and resume ordering")
print("PASS 7 actual MSDC callback cases, including request failure and partial clock-enable failure")
print("PASS 16 actual descriptor/topology admission cases; no MT6990 or removable-host inference")
