// ER701 firmware 1.0.5 MediaTek MIPC latest-CA-measurement adapter.
//
// This is a read-only adapter for MIPC_NW_GET_LATEST_CA_MEASUREMENT_REQ
// (message 1277). The request has no proprietary TLVs. Its reply layouts and
// maximum counts are copied exactly from the FG370 SDK's generated
// mipc_msg_tlv_const.h. Symbols are resolved from the modem's own
// libmipc_msg.so so the helper has no private SDK runtime dependency.
#include <dlfcn.h>
#ifndef ER701_RADIO_LIBRARY
#define ER701_RADIO_LIBRARY "/usr/lib/libmipc_msg.so"
#endif
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
static void expired(int sig) { (void)sig; _exit(124); }

#define MIPC_NW_GET_LATEST_CA_MEASUREMENT_REQ 1277
#define MIPC_MSG_PS0 16
#define MIPC_T_RESULT 0
#define LTE_LIST 0x100
#define NR_LIST 0x101
#define LTE_LIST_V1 0x102
#define NR_LIST_V1 0x103
#define MAX_LTE 5
#define MAX_NR 8

typedef struct mipc_msg mipc_msg_t;
typedef int (*mipc_init_fn)(const char *);
typedef void (*mipc_deinit_fn)(void);
typedef mipc_msg_t *(*msg_init_fn)(uint16_t, int);
typedef void (*msg_deinit_fn)(mipc_msg_t *);
typedef mipc_msg_t *(*msg_sync_timeout_fn)(mipc_msg_t *);
typedef void (*set_timeout_fn)(uint32_t);
typedef void *(*get_val_fn)(mipc_msg_t *, uint16_t, uint16_t *);
typedef void *(*get_idx_fn)(mipc_msg_t *, uint16_t, uint16_t, uint16_t *);

#pragma pack(push, 1)
typedef struct {
    char type[12];
    uint16_t path_loss;
    uint16_t rank;
    int32_t rsrp;
    int32_t rsrq;
    int32_t snr;
    int32_t rssi;
} lte_meas;

typedef struct {
    char type[12];
    uint16_t cell_index;
    uint16_t path_loss;
    uint16_t rank;
    uint8_t padding[2];
    int32_t rsrp;
    int32_t rsrq;
    int32_t snr;
    int32_t rssi;
    int32_t measbw_rssi;
} lte_meas_v1;

typedef struct {
    char type[12];
    uint16_t path_loss;
    uint16_t rank;
    int32_t best_beam_rsrp;
    int32_t rsrp;
    int32_t rsrq;
    uint32_t best_beam_id;
    int32_t ssb_snr_avg;
    int32_t ssb_rsrp_avg;
    int32_t trs_snr_avg;
    int32_t trs_rsrp_avg;
    int32_t snr;
    int32_t rssi;
} nr_meas;

typedef struct {
    char type[12];
    uint16_t cell_index;
    uint16_t path_loss;
    uint16_t rank;
    uint8_t padding[2];
    int32_t best_beam_rsrp;
    int32_t rsrp;
    int32_t rsrq;
    uint32_t best_beam_id;
    int32_t ssb_snr_avg;
    int32_t ssb_rsrp_avg;
    int32_t trs_snr_avg;
    int32_t trs_rsrp_avg;
    int32_t snr;
    int32_t rssi;
    int32_t bwp_rssi;
} nr_meas_v1;
#pragma pack(pop)

_Static_assert(sizeof(lte_meas) == 32, "unexpected LTE measurement ABI");
_Static_assert(sizeof(lte_meas_v1) == 40, "unexpected LTE v1 measurement ABI");
_Static_assert(sizeof(nr_meas) == 56, "unexpected NR measurement ABI");
_Static_assert(sizeof(nr_meas_v1) == 64, "unexpected NR v1 measurement ABI");

static void safe_type(char out[13], const char in[12]) {
    memcpy(out, in, 12);
    out[12] = '\0';
    for (int i = 0; i < 12; i++) {
        if (out[i] == '\0') break;
        if ((unsigned char)out[i] < 32 || (unsigned char)out[i] > 126 || out[i] == '\t') out[i] = '?';
    }
}

static int emit_lte_v1(get_idx_fn get_idx, mipc_msg_t *reply) {
    int count = 0;
    for (uint16_t i = 0; i < MAX_LTE; i++) {
        uint16_t len = 0;
        lte_meas_v1 *m = (lte_meas_v1 *)get_idx(reply, LTE_LIST_V1, i, &len);
        if (!m) break;
        if (len != sizeof(*m)) {
            fprintf(stderr, "short LTE v1 measurement at %u: %u\n", i, len);
            return -1;
        }
        char type[13]; safe_type(type, m->type);
        printf("LTE_V1\t%u\t%u\t%s\t%u\t%u\t%d\t%d\t%d\t%d\t%d\n",
               i, m->cell_index, type, m->path_loss, m->rank,
               m->rsrp, m->rsrq, m->snr, m->rssi, m->measbw_rssi);
        count++;
    }
    return count;
}

static int emit_nr_v1(get_idx_fn get_idx, mipc_msg_t *reply) {
    int count = 0;
    for (uint16_t i = 0; i < MAX_NR; i++) {
        uint16_t len = 0;
        nr_meas_v1 *m = (nr_meas_v1 *)get_idx(reply, NR_LIST_V1, i, &len);
        if (!m) break;
        if (len != sizeof(*m)) {
            fprintf(stderr, "short NR v1 measurement at %u: %u\n", i, len);
            return -1;
        }
        char type[13]; safe_type(type, m->type);
        printf("NR_V1\t%u\t%u\t%s\t%u\t%u\t%d\t%d\t%d\t%d\t%d\t%u\t%d\t%d\t%d\t%d\n",
               i, m->cell_index, type, m->path_loss, m->rank,
               m->rsrp, m->rsrq, m->snr, m->rssi, m->best_beam_rsrp,
               m->best_beam_id, m->ssb_snr_avg, m->ssb_rsrp_avg,
               m->trs_snr_avg, m->trs_rsrp_avg);
        count++;
    }
    return count;
}

static int emit_lte_legacy(get_idx_fn get_idx, mipc_msg_t *reply) {
    int count = 0;
    for (uint16_t i = 0; i < MAX_LTE; i++) {
        uint16_t len = 0;
        lte_meas *m = (lte_meas *)get_idx(reply, LTE_LIST, i, &len);
        if (!m) break;
        if (len != sizeof(*m)) return -1;
        char type[13]; safe_type(type, m->type);
        printf("LTE\t%u\t%u\t%s\t%u\t%u\t%d\t%d\t%d\t%d\n",
               i, i, type, m->path_loss, m->rank, m->rsrp, m->rsrq, m->snr, m->rssi);
        count++;
    }
    return count;
}

static int emit_nr_legacy(get_idx_fn get_idx, mipc_msg_t *reply) {
    int count = 0;
    for (uint16_t i = 0; i < MAX_NR; i++) {
        uint16_t len = 0;
        nr_meas *m = (nr_meas *)get_idx(reply, NR_LIST, i, &len);
        if (!m) break;
        if (len != sizeof(*m)) return -1;
        char type[13]; safe_type(type, m->type);
        printf("NR\t%u\t%u\t%s\t%u\t%u\t%d\t%d\t%d\t%d\t%d\t%u\t%d\t%d\t%d\t%d\n",
               i, i, type, m->path_loss, m->rank, m->rsrp, m->rsrq, m->snr,
               m->rssi, m->best_beam_rsrp, m->best_beam_id, m->ssb_snr_avg,
               m->ssb_rsrp_avg, m->trs_snr_avg, m->trs_rsrp_avg);
        count++;
    }
    return count;
}

int main(int argc, char **argv) {
    (void)argv;
    if (argc != 1) return 2;
    signal(SIGALRM, expired); alarm(5);
    int output=dup(STDOUT_FILENO);
    if(output<0 || dup2(STDERR_FILENO,STDOUT_FILENO)<0) return 70;
    void *lib = dlopen(ER701_RADIO_LIBRARY, RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "cannot load libmipc_msg.so: %s\n", dlerror()); return 3; }
#define LOAD(name, type) type name = (type)dlsym(lib, #name)
    LOAD(mipc_init, mipc_init_fn);
    LOAD(mipc_deinit, mipc_deinit_fn);
    LOAD(mipc_msg_init, msg_init_fn);
    LOAD(mipc_msg_deinit, msg_deinit_fn);
    LOAD(mipc_msg_sync_timeout, msg_sync_timeout_fn);
    LOAD(mipc_msg_set_timeout_once, set_timeout_fn);
    LOAD(mipc_msg_get_val_ptr, get_val_fn);
    LOAD(mipc_msg_get_idx_ptr, get_idx_fn);
#undef LOAD
    if (!mipc_init || !mipc_deinit || !mipc_msg_init || !mipc_msg_deinit ||
        !mipc_msg_sync_timeout || !mipc_msg_set_timeout_once ||
        !mipc_msg_get_val_ptr || !mipc_msg_get_idx_ptr) {
        fputs("required MIPC symbols unavailable\n", stderr);
        return 4;
    }
    // Firmware maps registered client names to CCCI MIPC ports. An unknown
    // name deliberately sleeps before falling back, so use the same short-lived
    // client identity as the firmware's own command-line reader.
    if (mipc_init("atci") != 0) {
        fputs("MIPC initialisation failed\n", stderr);
        return 5;
    }
    mipc_msg_t *request = mipc_msg_init(MIPC_NW_GET_LATEST_CA_MEASUREMENT_REQ, MIPC_MSG_PS0);
    if (!request) { mipc_deinit(); fputs("MIPC request allocation failed\n", stderr); return 6; }
    mipc_msg_set_timeout_once(2000);
    mipc_msg_t *reply = mipc_msg_sync_timeout(request);
    mipc_msg_deinit(request);
    if (!reply) { mipc_deinit(); fputs("MIPC latest-CA-measurement timed out\n", stderr); return 7; }

    uint16_t result_len = 0;
    uint32_t result=UINT32_MAX;
    const void *result_ptr=mipc_msg_get_val_ptr(reply,MIPC_T_RESULT,&result_len);
    if(result_ptr && result_len==4)memcpy(&result,result_ptr,4);
    if (result != 0) {
        fprintf(stderr, "MIPC latest-CA-measurement failed: result=%u\n",result);
        mipc_msg_deinit(reply); mipc_deinit(); return 8;
    }

    if(dup2(output,STDOUT_FILENO)<0) return 70;
    close(output);
    int lte = emit_lte_v1(mipc_msg_get_idx_ptr, reply);
    int nr = emit_nr_v1(mipc_msg_get_idx_ptr, reply);
    if (lte == 0) lte = emit_lte_legacy(mipc_msg_get_idx_ptr, reply);
    if (nr == 0) nr = emit_nr_legacy(mipc_msg_get_idx_ptr, reply);
    mipc_msg_deinit(reply);
    mipc_deinit();
    if (lte < 0 || nr < 0) return 9;
    printf("DONE\t%d\t%d\n", lte, nr);
    return 0;
}
