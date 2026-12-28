/*
 * cellscan.h — MC7510 cross-operator cell scanner (MIPC 0x044b ONLINE_CUS_DEP).
 *
 * Shared definitions + decoder API used by BOTH:
 *   - cellscan_shim.c  (LD_PRELOAD in-process extension of zte_topsw_nwinfo)
 *   - the offline host tests (mock TLV source)
 *
 * TLV field layout is taken from static analysis of zte_topsw_nwinfo
 * (FUN_0042a968 / FUN_0042bbb8), cross-checked against the Y5/Quectel
 * transaction description. See NWINFO-044B-CALLGRAPH-20261014.md.
 *
 * NOTHING here talks to the modem directly; all modem access goes through the
 * tlv_api_t accessor vtable so the decoder is testable offline.
 */
#ifndef CELLSCAN_H
#define CELLSCAN_H
#include <stdint.h>
#include <stddef.h>

/* ---- request (matches the proven Y5 ONLINE_CUS_DEP transaction) ---- */
#define MIPC_NW_CELL_MEASUREMENT_REQ 0x044b   /* id 1099 */
#define MIPC_PS0                     0x10     /* PS=16, as all ZTE nwinfo calls use */

#define TLV_REQ_START      0x0100   /* 1B = 0x01  (start op)               */
#define TLV_REQ_MODE       0x0103   /* 1B = 0x00  (0 == ONLINE_CUS_DEP)    */
#define TLV_REQ_RATMASK    0x0104   /* 2B RAT mask (Y5 uses 0x0084)        */

#define RATMASK_LTE_NR     0x0084
#define RATMASK_LTE_ONLY   0x0004
#define RATMASK_NR_ONLY    0x0080

/* ---- response TLVs ---- */
#define TLV_RESULT         0x0000   /* MIPC_T_RESULT (u32)                 */
#define TLV_LTE_COUNT      0x0103
#define TLV_NR_COUNT       0x0106
#define TLV_LTE_CELLS      0x8104   /* array, 29B/record                   */
#define TLV_LTE_PLMN       0x8105   /* per-cell indexed, 39B/entry         */
#define TLV_LTE_RADIO      0x8109   /* array, 6B/record {band u16, bw i32} */
#define TLV_NR_CELLS       0x8107
#define TLV_NR_PLMN        0x8108
#define TLV_NR_RADIO       0x810a

/* record strides / field offsets (byte offsets within a cell record) */
#define CELL_STRIDE   0x1d  /* 29 */
#define CELL_OFF_RAT   0
#define CELL_OFF_ARFCN 1
#define CELL_OFF_PCI   5
#define CELL_OFF_RSRP  9
#define CELL_OFF_RSRQ  0xd
#define CELL_OFF_SNR   0x11
#define CELL_OFF_CID   0x15
#define RADIO_STRIDE  6
#define RADIO_OFF_BAND 0
#define RADIO_OFF_BW   2
#define PLMN_STRIDE   0x27  /* 39 */
#define PLMN_OFF_ID    0    /* char[7]  numeric "MCCMNC" + NUL             */
#define PLMN_OFF_NAME  7    /* char[32] operator name                      */

/* RSRP/RSRQ engineering-unit scale. The Y5 output shows quarter-step
 * fractions (-94.75, -7.25), implying 0.25 dB resolution. This is INFERRED
 * and MUST be confirmed against a real MC7510 capture before trusting the
 * dBm values; the raw integers are always preserved regardless. */
#define SIGNAL_SCALE 0.25

/* ---- decoded model ---- */
typedef struct { char id[8]; char name[33]; } plmn_t;
typedef struct {
    int      is_nr;          /* 0 = LTE, 1 = NR (from which array it came) */
    uint8_t  rat_raw;
    int32_t  arfcn, pci;
    int32_t  rsrp_raw, rsrq_raw, snr_raw;
    uint64_t cid;
    uint16_t band;
    int32_t  bw;
    int      n_plmn;
    plmn_t   plmn[8];
} cell_t;

#define CELLSCAN_MAX_CELLS 512
typedef enum {
    CS_REQUEST_ACCEPTED, CS_IN_PROGRESS, CS_COMPLETE,
    CS_FAILED, CS_TIMED_OUT, CS_NO_CELLS, CS_IDLE_
} cs_status_t;

typedef struct {
    cs_status_t status;
    uint32_t    result_code;   /* MIPC_T_RESULT                            */
    uint16_t    rat_mask;
    int         lte_count_tlv;  /* value of 0x0103 count TLV (may differ)  */
    int         nr_count_tlv;   /* value of 0x0106                         */
    int         n_cells;
    cell_t      cells[CELLSCAN_MAX_CELLS];
} scan_result_t;

/* TLV accessor vtable — real libmipc in the shim, a mock in the tests.
 * Semantics mirror libmipc_msg.so exactly:
 *   get_val(msg, tag, &len)         -> ptr to whole TLV value, or NULL
 *   get_idx(msg, tag, idx, &len)    -> ptr to idx-th repeated TLV, or NULL
 *   get_num(msg, tag)               -> count of repeated TLVs with tag      */
typedef struct {
    const uint8_t *(*get_val)(void *msg, uint16_t tag, uint16_t *len);
    const uint8_t *(*get_idx)(void *msg, uint16_t tag, uint16_t idx, uint16_t *len);
    uint16_t       (*get_num)(void *msg, uint16_t tag);
} tlv_api_t;

/* Decode a CNF message into out. Returns 0 on success (out->status set to a
 * terminal state), <0 on hard decode error (err filled). A NULL msg is treated
 * as a transport failure (CS_FAILED), never as completion. */
int cellscan_decode(const tlv_api_t *api, void *msg,
                    scan_result_t *out, char *err, size_t errlen);

/* Serialise to the results.json representation (raw + engineering units,
 * all PLMNs retained). Returns bytes written (excl NUL), or -1 on overflow. */
int cellscan_to_json(const scan_result_t *r, char *buf, size_t buflen);

/* Short status.json. */
int cellscan_status_json(const scan_result_t *r, char *buf, size_t buflen);

const char *cs_status_name(cs_status_t s);

/* Request builder, abstracted over the TLV-add primitive so it is identical in
 * the shim (wrapping real mipc_msg_add_tlv) and in offline tests (recording).
 * Adds TLV_REQ_START=1, TLV_REQ_MODE=0, and TLV_REQ_RATMASK=rat_mask (2B LE).
 * Returns 0 on success, <0 if any add failed. */
typedef int (*tlv_add_fn)(void *ctx, uint16_t tag, uint16_t len, const void *val);
int cellscan_build_request(void *ctx, tlv_add_fn add, uint16_t rat_mask);

/* Raw capture: re-serialise the response's TLVs into a self-describing blob so
 * the exact bytes can be replayed offline. Record = [u16 tag][u16 idx][u16 len]
 * [len bytes], little-endian. Message-agnostic: sweeps tag ranges, so it works
 * for both 0x044b and 0x0423 CNFs. NOTE: a faithful re-serialisation of the
 * decoded TLVs (libmipc hides the on-wire buffer), not literal wire bytes.
 * Returns bytes written, or -1 on overflow. */
int cellscan_raw_capture(const tlv_api_t *api, void *msg, uint8_t *out, size_t cap);

/* Hard cap on a captured raw response. Bounds BOTH queue depth (single buffer)
 * and allocation size. A full LTE+NR cross-operator survey is a few KB; 32 KiB
 * is generous. cellscan_raw_capture returns -1 past this, and callers treat an
 * over-size response as a failed capture rather than allocating unboundedly. */
#define CELLSCAN_RAW_MAX 32768

/* ---- raw TLV source: decode a cellscan_raw_capture blob offline ---- */
typedef struct { uint16_t tag, idx, len; const uint8_t *p; } rawent_t;
/* Worst case within CELLSCAN_RAW_MAX is ~5461 min-size TLVs; real responses are
 * ~70. 2048 covers reality with margin; rawsrc_open fails safely past it. */
typedef struct { rawent_t e[2048]; int n; } rawsrc_t;
int rawsrc_open(rawsrc_t *s, const uint8_t *buf, size_t len);  /* 0 ok, -1 malformed/too many */
extern const tlv_api_t RAWSRC_API;   /* use with msg = (rawsrc_t*) */

/* ================= Design A: one-shot 0x044b on the daemon's uloop =========
 * Core logic, abstracted over injectable ops so it is unit-testable with a mock
 * uloop + mock mipc (no dlsym, no device). The real interposer wires ops to the
 * device's uloop_timeout_set + libmipc via dlsym(RTLD_NEXT).
 *
 * Invariants proven by the tests:
 *  - scheduling NEVER issues a MIPC request (no recursion from an interposed
 *    MIPC call); the submit happens only in the uloop tick callback;
 *  - at most one scan in flight (concurrency guard);
 *  - the tick timeout object is owned by the module (stays valid across ticks);
 *  - the raw response buffer is heap-owned and freed exactly once on drain;
 *  - a NULL response is recorded as failed, never complete.
 */
typedef struct {
    int   (*uloop_timeout_set)(void *timeout_obj, int msecs);
    void *(*mipc_init)(uint32_t message, uint32_t ps);
    int   (*mipc_add)(void *req, uint16_t tag, uint16_t len, const void *val);
    int   (*mipc_async)(void *req, void (*cb)(void *resp, void *priv), void *priv);
    void  (*mipc_deinit)(void *req);
    void  (*on_result_ready)(void);   /* optional: signal the writer; may be NULL */
} da_ops_t;

/* Configure once. tick_obj points at a caller-owned (static) uloop_timeout-
 * sized object; capture_api reads the response in da_async_cb (real mipc
 * getters in prod, mock in test). */
void        da_configure(const da_ops_t *ops, const tlv_api_t *capture_api, void *tick_obj);
void        da_arm(uint16_t rat_mask);      /* request one scan (ignored if busy) */
int         da_is_armed(void);
void        da_install_tick(void);          /* call on the uloop thread (from interposed uloop_run_timeout) */
void        da_tick(void);                   /* the periodic uloop callback (uloop thread) */
void        da_async_cb(void *resp, void *priv); /* libmipc rx-thread callback: capture only */
const uint8_t *da_pending_raw(size_t *len);  /* captured bytes, valid until da_drain; NULL if none */
int         da_drain(scan_result_t *out);    /* decode pending raw into out, free it; 1 if drained else 0 */
cs_status_t da_status(void);
void        da_reset(void);                  /* test helper: back to idle, free any buffer */

#endif
