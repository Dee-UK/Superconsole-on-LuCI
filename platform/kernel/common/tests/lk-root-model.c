/* Owned boundary model: observe queued native operations, never select a live slot. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef unsigned uint;
#define BOOTCTRL_SUFFIX_A "_a"
#define BOOTCTRL_SUFFIX_B "_b"
#define BOOT_FROM_EMMC 0
#define BOOT_FROM_SNAND 1
#define BOOT_FROM_PNAND 2
#define TRAP_TEST_RD 0
#define BOOT_TRAP_MASK 0xff
static const char *suffix;
static unsigned storage;
static unsigned appends, substitutions;
static const char *old_arg, *new_arg, *slot_arg;
const char *get_suffix(void) { return suffix; }
unsigned readl(unsigned reg) { assert(reg == TRAP_TEST_RD); return storage; }
unsigned platform_get_boot_storage(unsigned trap) { return trap; }
void kcmdline_append(const char *arg) { appends++; slot_arg=arg; }
void kcmdline_subst(const char *old, const char *new) { substitutions++; old_arg=old; new_arg=new; }
@@NATIVE@@
int main(void) {
    const char *suffixes[]={"_a","_b","","_unknown"};
    unsigned cases=0;
    for (unsigned s=0;s<4;s++) for (unsigned t=0;t<4;t++) {
        suffix=suffixes[s]; storage=t; appends=substitutions=0;
        old_arg=new_arg=slot_arg=NULL;
        bootctrl_init(0);
        if (s<2) {
            assert(appends==1 && strcmp(slot_arg,s==0?"bootslot=a":"bootslot=b")==0);
            if (t<3) {
                assert(substitutions==1 && strcmp(old_arg,EMMC_KCMDLINE_ROOT)==0);
                assert(strcmp(new_arg,s==0?EMMC_KCMDLINE_ROOT_A:EMMC_KCMDLINE_ROOT_B)==0);
            } else assert(!substitutions);
        } else assert(!appends && !substitutions);
        cases++;
    }
    printf("PASS %u actual slot-hook cases; no kcmdline finalization, signature or device operation\n",cases);
    return 0;
}
