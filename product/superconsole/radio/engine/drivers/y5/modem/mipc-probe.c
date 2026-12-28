#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef void mipc_msg_t;

extern int mipc_init(const char *name);
extern void mipc_deinit(void);
extern mipc_msg_t *mipc_msg_init(uint32_t message, uint32_t ps);
extern int mipc_msg_add_tlv(mipc_msg_t *message, uint16_t tag, uint16_t length,
                            const void *value);
extern mipc_msg_t *mipc_msg_sync_timeout(mipc_msg_t *request);
extern void *mipc_msg_get_val_ptr(mipc_msg_t *message, uint16_t tag,
                                  uint16_t *length);
extern uint16_t mipc_msg_get_tlv_num(mipc_msg_t *message, uint16_t tag);
extern void mipc_msg_deinit(mipc_msg_t *message);
extern void mipc_msg_set_timeout_once(uint32_t timeout_ms);

static void dump_tags(mipc_msg_t *response, uint16_t lo, uint16_t hi) {
    for (uint32_t tag = lo; tag <= hi; tag++) {
        uint16_t count = mipc_msg_get_tlv_num(response, (uint16_t)tag);
        uint16_t length = 0;
        unsigned char *value = mipc_msg_get_val_ptr(response, (uint16_t)tag, &length);
        if (!count && !value) continue;
        printf("  tag 0x%04x count=%u len=%u", (unsigned)tag, count, length);
        if (value && length && length <= 16) {
            printf(" data=");
            for (uint16_t i = 0; i < length; i++) printf("%02x", value[i]);
        }
        putchar('\n');
    }
}

static void dump_full(mipc_msg_t *response) {
    const uint16_t tags[] = {0x8103, 0x8104, 0x8107, 0x8109, 0x810a, 0x810b};
    for (unsigned t = 0; t < sizeof(tags)/sizeof(tags[0]); t++) {
        uint16_t length = 0;
        unsigned char *v = mipc_msg_get_val_ptr(response, tags[t], &length);
        if (!v || !length) continue;
        printf("  FULL 0x%04x len=%u:", tags[t], length);
        for (uint16_t i = 0; i < length && i < 1024; i++) printf("%s%02x", i % 32 ? "" : "\n    ", v[i]);
        putchar('\n');
    }
}

static int try_msg(uint32_t msgid, uint32_t ps, int with_tlvs) {
    printf("---- msg=0x%04x ps=0x%x tlvs=%d ----\n", msgid, ps, with_tlvs);
    mipc_msg_t *request = mipc_msg_init(msgid, ps);
    if (!request) {
        puts("mipc_msg_init failed");
        return 1;
    }
    if (with_tlvs) {
        uint8_t one = 1, zero = 0;
        printf("add 0x0100=%d\n", mipc_msg_add_tlv(request, 0x0100, 1, &one));
        printf("add 0x0103=%d\n", mipc_msg_add_tlv(request, 0x0103, 1, &zero));
    }
    mipc_msg_set_timeout_once(8000);
    mipc_msg_t *response = mipc_msg_sync_timeout(request);
    mipc_msg_deinit(request);
    if (!response) {
        puts("no confirmation");
        return 2;
    }
    puts("got response:");
    dump_tags(response, 0x0000, 0x0120);
    dump_tags(response, 0x8100, 0x8110); dump_full(response);
    mipc_msg_deinit(response);
    return 0;
}

int main(int argc, char **argv) {
    const char *name = "mipc_wan_cli";
    if (argc > 1) name = argv[1];
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);

    int init_rc = mipc_init(name);
    printf("mipc_init(%s)=%d\n", name, init_rc);
    if (init_rc < 0) return 1;

    /* Known-good / promising NW reads */
    try_msg(0x0423, 0x10, 0); /* GET_BASE_STATIONS bare */
    try_msg(0x0423, 0x00, 0);
    try_msg(0x0411, 0x10, 0); /* GET_SIGNAL */
    /* TLV form of 0x044b hangs the Y5: not sent */
    try_msg(0x044b, 0x10, 0); /* CELL_MEASUREMENT bare */
    try_msg(0x0401, 0x10, 0); /* GET_RADIO_STATE */

    mipc_deinit();
    return 0;
}
