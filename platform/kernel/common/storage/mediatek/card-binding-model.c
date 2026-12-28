/* Owned native admission model. No GPIO, card, regulator or MMIO operations. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#define EPROBE_DEFER 517
struct device_node { unsigned legacy; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
struct mmc_host { uint32_t ocr_avail; };
int parse_error,supply_error,vcore_error,parse_calls,supply_calls,vcore_calls;
uint32_t ocr;
bool of_property_present(struct device_node *np,const char *name) {
    unsigned bit=!strcmp(name,"power-gpio")?1:!strcmp(name,"power-gpios")?2:!strcmp(name,"only-1_8v")?4:0;
    assert(bit);return np->legacy&bit;
}
int dev_err_probe(struct device *dev,int error,const char *format) { assert(dev && error<0 && format);return error; }
int mmc_of_parse(struct mmc_host *mmc) { assert(mmc);parse_calls++;return parse_error; }
int mmc_regulator_get_supply(struct mmc_host *mmc) { supply_calls++;if (!supply_error)mmc->ocr_avail=ocr;return supply_error; }
int msdc_request_vcore(struct device *dev) { assert(dev);vcore_calls++;return vcore_error; }
static int native_card_probe(struct platform_device *pdev,struct mmc_host *mmc) {
    int ret;
@@NATIVE@@
    return 0;
}
int main(void) {
    unsigned cases=0;int errors[]={0,-EPROBE_DEFER,-EINVAL,-EIO};
    for(unsigned legacy=0;legacy<8;legacy++)for(unsigned p=0;p<4;p++)
    for(unsigned s=0;s<4;s++)for(unsigned v=0;v<4;v++)for(unsigned card=0;card<2;card++) {
        struct device_node np={legacy};struct platform_device pd={{&np}};struct mmc_host mmc={0};
        parse_error=errors[p];supply_error=errors[s];vcore_error=errors[v];ocr=card?0x00e00000:0;
        parse_calls=supply_calls=vcore_calls=0;
        int expected=legacy?-EINVAL:parse_error?parse_error:supply_error?supply_error:!card?-EINVAL:vcore_error;
        assert(native_card_probe(&pd,&mmc)==expected);
        assert(parse_calls==!legacy);
        assert(supply_calls==(!legacy&&!parse_error));
        assert(vcore_calls==(!legacy&&!parse_error&&!supply_error&&card));
        cases++;
    }
    assert(cases==1024);puts("PASS 1024 native MMC card-binding cases; legacy GPIO refusal, pwrseq/supply defer and nonempty OCR before VCORE/clock handoff");return 0;
}
