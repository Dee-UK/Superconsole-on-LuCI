/* Owned boundary model. The native routines are supplied only from private CAS. */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
#define __iomem
#define MAX_CLKS 4
#define MAX_SUBSYS_CLKS 8
#define PWR_ON_BIT (1U << 2)
#define PWR_ON_2ND_BIT (1U << 3)
#define PWR_CLK_DIS_BIT (1U << 4)
#define PWR_ISO_BIT (1U << 1)
#define PWR_RST_B_BIT 1U
#define NETSYS_S_SRAM_CON 0x384
#define MTK_SCPD_IS_PWR_CON_ON 1U
#define MTK_SCPD_CAPS(d, flag) ((d)->data->caps & (flag))
#define MTK_POLL_DELAY_US 10
#define MTK_POLL_TIMEOUT 1000000
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
struct generic_pm_domain { const char *name; };
struct scp_domain_data { u32 sta_mask; int ctl_offs; unsigned caps; };
struct scp { void *base; struct { int pwr_sta_offs, pwr_sta2nd_offs; } ctrl_reg; void *dev; };
struct scp_domain {
    struct generic_pm_domain genpd;
    struct scp *scp;
    void *clk[MAX_CLKS], *subsys_clk[MAX_SUBSYS_CLKS];
    const struct scp_domain_data *data;
};
static u32 registers[1024];
static int regulator_error, clock_error, sram_error, bus_error;
static int regulator_enables, regulator_disables, basic_enables, basic_disables;
static int subsystem_enables, subsystem_disables, sram_calls, bus_calls, polls;
static bool ack_seen;
static int log_error;
static char log_phase[40];
static u32 readl(void *addr) { return *(u32 *)addr; }
static void writel(u32 value, void *addr)
{
    if (addr == (void *)&registers[0x33c / 4]) {
        if ((value & PWR_RST_B_BIT) || !(value & PWR_ISO_BIT) || !(value & PWR_CLK_DIS_BIT))
            assert(ack_seen); /* Never release isolation/reset before acknowledgement. */
    }
    *(u32 *)addr = value;
}
static int scpsys_regulator_enable(struct scp_domain *d)
{ (void)d; regulator_enables++; return regulator_error; }
static void scpsys_regulator_disable(struct scp_domain *d)
{ (void)d; regulator_disables++; }
static int scpsys_clk_enable(void **clks, int count)
{
    (void)clks;
    if (count == MAX_CLKS) { basic_enables++; return clock_error; }
    assert(ack_seen); subsystem_enables++; return 0;
}
static void scpsys_clk_disable(void **clks, int count)
{ (void)clks; if (count == MAX_CLKS) basic_disables++; else subsystem_disables++; }
static int scpsys_sram_enable(struct scp_domain *d, void *addr)
{ (void)d; (void)addr; assert(ack_seen); sram_calls++; return sram_error; }
static int scpsys_netsys_sram_enable(struct scp_domain *d, void *addr)
{ return scpsys_sram_enable(d, addr); }
static int scpsys_medsys_sram_enable(struct scp_domain *d, void *addr)
{ return scpsys_sram_enable(d, addr); }
static int scpsys_bus_protect_disable(struct scp_domain *d)
{ (void)d; assert(ack_seen); bus_calls++; return bus_error; }
#define dev_err(dev, format, name, phase, ret) do { \
    (void)(dev); (void)(format); (void)(name); log_error = (ret); \
    snprintf(log_phase, sizeof(log_phase), "%s", (phase)); \
} while (0)
/* Duration is modeled: exercise the native predicate/condition, not a 1s busy wait. */
#define readx_poll_timeout_atomic(op, d, value, condition, delay, timeout) ({ \
    assert((delay) == 10 && (timeout) == 1000000); \
    assert((registers[0x33c / 4] & (PWR_ON_BIT | PWR_ON_2ND_BIT)) == \
           (PWR_ON_BIT | PWR_ON_2ND_BIT)); \
    polls++; (value) = op(d); ack_seen = !!(condition); \
    ack_seen ? 0 : -ETIMEDOUT; \
})
@@NATIVE@@
static void reset(void)
{
    memset(registers, 0, sizeof(registers));
    registers[0x33c / 4] = PWR_ISO_BIT | PWR_CLK_DIS_BIT;
    regulator_error = clock_error = sram_error = bus_error = 0;
    regulator_enables = regulator_disables = basic_enables = basic_disables = 0;
    subsystem_enables = subsystem_disables = sram_calls = bus_calls = polls = 0;
    ack_seen = false; log_error = 0; log_phase[0] = 0;
}
int main(void)
{
    struct scp controller = { .base = registers, .ctrl_reg = {0x16c, 0x170} };
    struct scp_domain_data data = { .sta_mask = 1U << 15, .ctl_offs = 0x33c };
    struct scp_domain domain = { .genpd = {"eth"}, .scp = &controller, .data = &data };
    unsigned cases = 0;
    for (unsigned first = 0; first < 2; first++) {
        for (unsigned second = 0; second < 2; second++) {
            reset(); registers[0x16c / 4] = first << 15; registers[0x170 / 4] = second << 15;
            int want = first && second ? 1 : (!first && !second ? 0 : -EINVAL);
            assert(scpsys_domain_is_on(&domain) == want); cases++;
            int result = scpsys_power_on(&domain.genpd); cases++;
            if (want == 1) {
                assert(result == 0 && sram_calls == 1 && bus_calls == 1);
                assert(regulator_disables == 0 && basic_disables == 0);
                assert(registers[0x33c / 4] == (PWR_ON_BIT | PWR_ON_2ND_BIT | PWR_RST_B_BIT));
            } else {
                assert(result == -ETIMEDOUT && log_error == -ETIMEDOUT);
                assert(strcmp(log_phase, "power-ack") == 0);
                assert(subsystem_enables == 0 && sram_calls == 0 && bus_calls == 0);
                assert(basic_disables == 1 && regulator_disables == 1);
                assert(registers[0x33c / 4] & PWR_ISO_BIT);
            }
        }
    }
    reset(); regulator_error = -ENODEV;
    assert(scpsys_power_on(&domain.genpd) == -ENODEV && basic_enables == 0 && polls == 0); cases++;
    reset(); clock_error = -EIO;
    assert(scpsys_power_on(&domain.genpd) == -EIO && polls == 0 && regulator_disables == 1); cases++;
    for (unsigned boundary = 0; boundary < 2; boundary++) {
        reset(); registers[0x16c / 4] = registers[0x170 / 4] = 1U << 15;
        if (boundary) bus_error = -EIO; else sram_error = -EIO;
        assert(scpsys_power_on(&domain.genpd) == -EIO);
        assert(subsystem_disables == 1 && basic_disables == 1 && regulator_disables == 1);
        assert(bus_calls == (int)boundary); cases++;
    }
    /* The optional control-register predicate is distinct and must not be forced on ETH. */
    reset(); data.caps = MTK_SCPD_IS_PWR_CON_ON;
    assert(scpsys_pwr_con_is_on(&domain) == 0); cases++;
    registers[0x33c / 4] |= 1U << 15;
    assert(scpsys_pwr_con_is_on(&domain) == 1); cases++;
    assert(scpsys_power_on(&domain.genpd) == 0 && polls == 1); cases++;
    assert(cases == 15);
    printf("PASS %u actual native scpsys predicate/sequencing/error cases\n", cases);
}
