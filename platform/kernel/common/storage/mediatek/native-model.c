/* Owned native boundary models; no register, regulator or storage I/O occurs. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define EPROBE_DEFER 517
#define MSDC_PAD_TUNE0 0xf0
#define IORESOURCE_MEM 1
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
@@PROFILE@@
struct device_node { bool request, supply; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
struct regulator { int voltage; };
struct resource { int unused; };
struct msdc_host { const struct mtk_mmc_compatible *dev_comp; void *top_base; };
struct regulator regulator;
struct resource resource;
u32 required_value;
int property_error, provider_error, voltage_error, action_error, release_error;
int regulator_gets, sets, actions, releases, warnings, errors;
void (*cleanup)(void *);
bool resource_present;
int map_error, maps;
bool of_property_present(struct device_node *node,const char *name) {
    if (!strcmp(name,"req-vcore"))return node->request;
    assert(!strcmp(name,"dvfsrc-vcore-supply"));return node->supply;
}
int of_property_read_u32(struct device_node *node,const char *name,u32 *value) {
    assert(node->request && !strcmp(name,"req-vcore"));
    if (property_error)return property_error;
    *value=required_value;return 0;
}
struct regulator *devm_regulator_get(struct device *dev,const char *name) {
    assert(dev->of_node->supply && !strcmp(name,"dvfsrc-vcore"));regulator_gets++;
    return provider_error ? ERR_PTR(provider_error) : &regulator;
}
int regulator_set_voltage(struct regulator *reg,int min,int max) {
    assert(reg==&regulator && max==INT_MAX);sets++;
    if (!min) {
        releases++;if (release_error)return release_error;
        reg->voltage=0;return 0;
    }
    assert(min==(int)required_value);
    if (voltage_error)return voltage_error;
    reg->voltage=min;return 0;
}
void pr_warn(const char *format,int error) {
    assert(strstr(format,"%d") && error==release_error);warnings++;
}
int dev_err_probe(struct device *dev,int error,const char *format) {
    assert(dev && format && error<0);errors++;return error;
}
int devm_add_action_or_reset(struct device *dev,void (*action)(void *),void *data) {
    assert(dev && data==&regulator && !cleanup);actions++;
    if (action_error) { action(data);return action_error; }
    cleanup=action;return 0;
}
struct resource *platform_get_resource(struct platform_device *dev,int kind,int index) {
    assert(dev && kind==IORESOURCE_MEM && index==1);return resource_present?&resource:NULL;
}
void *devm_ioremap_resource(struct device *dev,struct resource *res) {
    assert(dev && res==&resource);maps++;return map_error?ERR_PTR(map_error):&resource;
}
@@NATIVE@@
int main(void) {
    assert(mt6880_compat.clk_div_bits==12 && !mt6880_compat.recheck_sdio_irq &&
        !mt6880_compat.hs400_tune && mt6880_compat.pad_tune_reg==0xf0 &&
        mt6880_compat.async_fifo && mt6880_compat.data_tune && mt6880_compat.busy_check &&
        mt6880_compat.stop_clk_fix && mt6880_compat.enhance_rx && mt6880_compat.support_64g &&
        !mt6880_compat.use_internal_cd && mt6880_compat.needs_top_base);
    u32 values[]={0,1,750000,INT_MAX,(u32)INT_MAX+1,UINT32_MAX};
    int properties[]={0,-EINVAL,-EOVERFLOW};
    int providers[]={0,-EPROBE_DEFER,-ENODEV,-EIO};
    int voltages[]={0,-EINVAL,-EIO};
    unsigned cases=0;
    for (int request=0;request<2;request++)for (int supply=0;supply<2;supply++)
    for (unsigned v=0;v<6;v++)for (unsigned p=0;p<3;p++)for (unsigned g=0;g<4;g++)
    for (unsigned s=0;s<3;s++)for (int a=0;a<2;a++) {
        struct device_node node={request,supply};struct device dev={&node};
        regulator_gets=sets=actions=releases=warnings=errors=0;cleanup=NULL;regulator.voltage=0;
        required_value=values[v];property_error=properties[p];provider_error=providers[g];
        voltage_error=voltages[s];action_error=a?-ENOMEM:0;release_error=0;
        int expected= !request&&!supply ? 0 : !request||!supply ? -EINVAL : property_error ? property_error :
            !required_value||required_value>INT_MAX ? -ERANGE : provider_error ? provider_error :
            voltage_error ? voltage_error : action_error;
        int ret=msdc_request_vcore(&dev);assert(ret==expected);
        bool got=request&&supply&&!property_error&&required_value&&required_value<=INT_MAX;
        bool set=got&&!provider_error;
        bool action=set&&!voltage_error;
        assert(regulator_gets==got && actions==action);
        if (action&&!action_error) {
            assert(cleanup && regulator.voltage==(int)required_value && sets==1 && !releases);
            cleanup(&regulator);cleanup=NULL;assert(!regulator.voltage && sets==2 && releases==1);
        } else {
            assert(!cleanup && !regulator.voltage);
            assert(sets==(set?1:0)+(action&&action_error?1:0));
            assert(releases==(action&&action_error?1:0));
        }
        cases++;
    }
    for (int needed=0;needed<2;needed++)for (int present=0;present<2;present++)for (unsigned e=0;e<4;e++) {
        struct mtk_mmc_compatible profile=mt6880_compat;profile.needs_top_base=needed;
        struct platform_device dev={0};struct msdc_host host={&profile,NULL};
        resource_present=present;map_error=providers[e];maps=0;
        int expected=present?map_error:needed?-EINVAL:0;
        assert(msdc_map_top(&dev,&host)==expected && maps==present);
        if (present&&!map_error)assert(host.top_base==&resource);
        if (!present)assert(!host.top_base);
        cases++;
    }
    release_error=-EIO;warnings=0;regulator.voltage=750000;
    msdc_release_vcore(&regulator);assert(warnings==1 && regulator.voltage==750000);cases++;
    printf("PASS %u native MMC profile/resource cases; TOP, errno/defer, optional/pair voltage and devres lifetime; no hardware\n",cases);
    return 0;
}
