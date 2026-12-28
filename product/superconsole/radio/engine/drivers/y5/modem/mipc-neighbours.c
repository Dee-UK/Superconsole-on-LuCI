#include <stdint.h>
#include <stdio.h>
#include <string.h>

/*
 * Y5 / MC7510 neighbour helper over MIPC.
 *
 * Prefer bare MIPC_NW_CELL_MEASUREMENT_REQ (0x044b): when MediaTek has no
 * neighbour measurements it returns result=0 with empty cell TLVs.
 * The ZTE/MC7510 TLV form (0x0100=1, 0x0103=0) hangs on the Y5 — do not use
 * it here unless --tlv is passed.
 *
 * Also reads GET_BASE_STATIONS (0x0423) and emits rows with state=0
 * (MIPC_STATE_NEIGHBORING). Serving cells (state=1) are omitted.
 */

typedef void mipc_msg_t;

extern int mipc_init(const char *name);
extern void mipc_deinit(void);
extern mipc_msg_t *mipc_msg_init(uint32_t message, uint32_t ps);
extern int mipc_msg_add_tlv(mipc_msg_t *message, uint16_t tag, uint16_t length,
                            const void *value);
extern mipc_msg_t *mipc_msg_sync_timeout(mipc_msg_t *request);
extern void *mipc_msg_get_val_ptr(mipc_msg_t *message, uint16_t tag,
                                  uint16_t *length);
extern void mipc_msg_deinit(mipc_msg_t *message);
extern void mipc_msg_set_timeout_once(uint32_t timeout_ms);

static int32_t i32(const uint8_t *p) {
    int32_t value;
    memcpy(&value, p, sizeof(value));
    return value;
}

static uint64_t u64(const uint8_t *p) {
    uint64_t value;
    memcpy(&value, p, sizeof(value));
    return value;
}

static uint16_t u16(const uint8_t *p) {
    uint16_t value;
    memcpy(&value, p, sizeof(value));
    return value;
}

static void print_meas_cells(const char *rat_name, mipc_msg_t *response,
                             uint16_t count_tag, uint16_t cells_tag,
                             uint16_t radio_tag) {
    uint16_t length = 0;
    const uint8_t *count_ptr = mipc_msg_get_val_ptr(response, count_tag, &length);
    unsigned count = count_ptr && length ? count_ptr[0] : 0;
    const uint8_t *cells = mipc_msg_get_val_ptr(response, cells_tag, &length);
    uint16_t cells_length = length;
    const uint8_t *radio = mipc_msg_get_val_ptr(response, radio_tag, &length);
    uint16_t radio_length = length;

    printf("%s_count %u\n", rat_name, count);
    if (!cells || cells_length < count * 29u) {
        return;
    }

    for (unsigned index = 0; index < count; index++) {
        const uint8_t *cell = cells + index * 29u;
        unsigned band = 0;
        int bandwidth = 0;
        if (radio && radio_length >= (index + 1u) * 6u) {
            const uint8_t *details = radio + index * 6u;
            band = u16(details);
            bandwidth = i32(details + 2);
        }
        /* Machine line for y5ctl / mc7510ctl parsers. */
        printf("NBR %s %u %d %d %d %d %d %d 0x%llX\n",
               rat_name, band, bandwidth, i32(cell + 1), i32(cell + 5),
               i32(cell + 9), i32(cell + 13), i32(cell + 17),
               (unsigned long long)u64(cell + 21));
    }
}

static mipc_msg_t *sync_msg(uint32_t msgid, int with_tlv) {
    mipc_msg_t *request = mipc_msg_init(msgid, 0x10);
    if (!request) return NULL;
    if (with_tlv) {
        uint8_t one = 1, zero = 0;
        mipc_msg_add_tlv(request, 0x0100, 1, &one);
        mipc_msg_add_tlv(request, 0x0103, 1, &zero);
    }
    mipc_msg_set_timeout_once(8000);
    mipc_msg_t *response = mipc_msg_sync_timeout(request);
    mipc_msg_deinit(request);
    return response;
}

int main(int argc, char **argv) {
    int with_tlv = 0;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--tlv") == 0) with_tlv = 1;
    }

    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);

    /* Name must map to ttyCMIPC6 on Y5 (mipc_wan_cli / mipc_test). */
    int init_rc = mipc_init("mipc_wan_cli");
    if (init_rc < 0) {
        fprintf(stderr, "mipc_init failed: %d\n", init_rc);
        return 1;
    }

    mipc_msg_t *response = sync_msg(0x044b, with_tlv);
    if (!response) {
        fprintf(stderr, "0x044b: no confirmation\n");
        mipc_deinit();
        return 2;
    }

    uint16_t length = 0;
    const uint8_t *result = mipc_msg_get_val_ptr(response, 0x0000, &length);
    unsigned result_code = 0;
    if (result && length >= 4) {
        memcpy(&result_code, result, 4);
    }
    printf("result %u\n", result_code);

    print_meas_cells("LTE", response, 0x0103, 0x8104, 0x8109);
    print_meas_cells("NR", response, 0x0106, 0x8107, 0x810a);
    mipc_msg_deinit(response);
    mipc_deinit();
    return 0;
}
