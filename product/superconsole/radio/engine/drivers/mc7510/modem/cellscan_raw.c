/* cellscan_raw.c — generic (message-agnostic) raw capture + raw source. */
#include "cellscan.h"
#include <string.h>

static int put(uint8_t *out, size_t cap, size_t *o,
               uint16_t tag, uint16_t idx, const uint8_t *data, uint16_t len) {
    if (*o + 6 + len > cap) return -1;
    out[(*o)++] = tag & 0xff; out[(*o)++] = tag >> 8;
    out[(*o)++] = idx & 0xff; out[(*o)++] = idx >> 8;
    out[(*o)++] = len & 0xff; out[(*o)++] = len >> 8;
    if (len) { memcpy(out + *o, data, len); *o += len; }
    return 0;
}

/* Sweep the TLV tag ranges a cell-measurement / base-station CNF uses and dump
 * whatever is present. Handles both singleton TLVs (count==1) and per-cell
 * repeated TLVs (0x8105/0x8108 etc., count==N via get_num/get_idx). */
static int sweep(const tlv_api_t *api, void *msg, uint16_t lo, uint16_t hi,
                 uint8_t *out, size_t cap, size_t *o) {
    for (uint32_t t = lo; t <= hi; t++) {
        uint16_t n = api->get_num ? api->get_num(msg, (uint16_t)t) : 0;
        if (n > 1) {                                 /* repeated: dump each index */
            for (uint16_t i = 0; i < n; i++) {
                uint16_t len = 0;
                const uint8_t *v = api->get_idx(msg, (uint16_t)t, i, &len);
                if (v && put(out, cap, o, (uint16_t)t, i, v, len) < 0) return -1;
            }
        } else {                                      /* singleton (or n==1) */
            uint16_t len = 0;
            const uint8_t *v = api->get_val(msg, (uint16_t)t, &len);
            if (v && put(out, cap, o, (uint16_t)t, 0, v, len) < 0) return -1;
        }
    }
    return 0;
}

int cellscan_raw_capture(const tlv_api_t *api, void *msg, uint8_t *out, size_t cap) {
    if (!api || !msg) return -1;
    size_t o = 0;
    if (sweep(api, msg, 0x0000, 0x0120, out, cap, &o) < 0) return -1;  /* result + counts/scalars */
    if (sweep(api, msg, 0x8100, 0x8120, out, cap, &o) < 0) return -1;  /* cell/PLMN/radio arrays */
    return (int)o;
}

/* ---- raw source (decode a capture blob) ---- */
int rawsrc_open(rawsrc_t *s, const uint8_t *buf, size_t len) {
    s->n = 0; size_t o = 0;
    while (o + 6 <= len) {
        if (s->n >= (int)(sizeof s->e / sizeof s->e[0])) return -1;
        uint16_t tag = buf[o] | (buf[o+1] << 8);
        uint16_t idx = buf[o+2] | (buf[o+3] << 8);
        uint16_t l   = buf[o+4] | (buf[o+5] << 8);
        o += 6; if (o + l > len) return -1;
        rawent_t *e = &s->e[s->n++];
        e->tag = tag; e->idx = idx; e->len = l; e->p = buf + o;
        o += l;
    }
    return 0;
}
static const uint8_t *rs_val(void *m, uint16_t tag, uint16_t *len) {
    rawsrc_t *s = (rawsrc_t *)m;
    for (int i = 0; i < s->n; i++) if (s->e[i].tag == tag) { if (len) *len = s->e[i].len; return s->e[i].p; }
    if (len) *len = 0; return NULL;
}
static const uint8_t *rs_idx(void *m, uint16_t tag, uint16_t idx, uint16_t *len) {
    rawsrc_t *s = (rawsrc_t *)m;
    for (int i = 0; i < s->n; i++) if (s->e[i].tag == tag && s->e[i].idx == idx) {
        if (len) *len = s->e[i].len; return s->e[i].p; }
    if (len) *len = 0; return NULL;
}
static uint16_t rs_num(void *m, uint16_t tag) {
    rawsrc_t *s = (rawsrc_t *)m; uint16_t c = 0;
    for (int i = 0; i < s->n; i++) if (s->e[i].tag == tag) c++;
    return c;
}
const tlv_api_t RAWSRC_API = { rs_val, rs_idx, rs_num };
