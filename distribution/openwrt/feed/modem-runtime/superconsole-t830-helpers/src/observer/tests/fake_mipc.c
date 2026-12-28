/* Stateful external MIPC-library simulator. No target/device access. */
#include "mipc_msg_host.h"
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
struct fake_message {
  uint8_t cid;
  unsigned sample;
  uint8_t storage[32];
};
static unsigned calls, allocated, freed;
static uint32_t timeout_ms;
static const char *scenario(void) {
  const char *s = getenv("ER701_FAKE_SCENARIO");
  return s ? s : "valid";
}
static bool is(const char *name) { return strcmp(scenario(), name) == 0; }
static bool ipv4_only(unsigned sample) {
  return is("retail_ipv4") || is("orphan_v6") || is("retail_dns_orphan") ||
         (is("retail_recover") && sample == 1);
}
static bool ipv6_only(unsigned sample) {
  return is("retail_ipv6") || (is("retail_recover") && sample == 3);
}
int32_t mipc_init(const char *name) {
  if (strcmp(name, "mipc_wan_cli"))
    _exit(71);
  printf("vendor diagnostic chatter\n");
  fflush(stdout);
  if (is("init_hang"))
    for (;;)
      pause();
  return is("init_failure") ? -1 : 0;
}
void mipc_deinit(void) {
  if (is("close_hang"))
    for (;;)
      pause();
  fprintf(stderr,
          "AUDIT requests=%u allocated=%u freed=%u timeout=%u setters=0\n",
          calls, allocated, freed, timeout_ms);
  if (allocated != freed)
    _exit(73);
}
mipc_msg_t *mipc_msg_init(uint16_t id, mipc_msg_sim_ps_id_enum sim) {
  if (id != MIPC_DATA_GET_CALL_REQ || sim != MIPC_MSG_PS0)
    _exit(72);
  if (is("request_oom"))
    return NULL;
  struct fake_message *m = calloc(1, sizeof(*m));
  if (m)
    allocated++;
  return (mipc_msg_t *)m;
}
void mipc_msg_deinit(mipc_msg_t *opaque) {
  if (opaque) {
    freed++;
    free(opaque);
  }
}
mipc_msg_api_result_enum mipc_msg_add_tlv(mipc_msg_t *opaque, uint16_t type,
                                          uint16_t size, const void *value) {
  if (type != MIPC_DATA_GET_CALL_REQ_T_ID || size != 1 || !value)
    _exit(72);
  ((struct fake_message *)opaque)->cid = *(const uint8_t *)value;
  return is("encode_failure") ? MIPC_MSG_API_RESULT_FAIL
                              : MIPC_MSG_API_RESULT_SUCCESS;
}
#ifndef SC_FAKE_MISSING_API
void mipc_msg_set_timeout_once(uint32_t timeout) { timeout_ms = timeout; }
#endif
mipc_msg_t *mipc_msg_sync_timeout(mipc_msg_t *opaque) {
  calls++;
  if (is("reply_hang"))
    for (;;)
      pause();
  if (is("reply_timeout") || ((is("recover") || is("retail_recover") || is("apn_absent_after_recover")) && calls == 2))
    return NULL;
  struct fake_message *reply = calloc(1, sizeof(*reply));
  if (!reply)
    return NULL;
  allocated++;
  reply->cid = ((struct fake_message *)opaque)->cid;
  reply->sample = calls;
  return (mipc_msg_t *)reply;
}
static void *number(struct fake_message *m, uint32_t n, uint16_t width,
                    uint16_t *length) {
  /* Deliberately unaligned storage tests the observer's bounded memcpy decode.
   */
  memcpy(m->storage + 1, &n, width);
  if (length)
    *length = width;
  return m->storage + 1;
}
void *mipc_msg_get_val_ptr(mipc_msg_t *opaque, uint16_t type,
                           uint16_t *length) {
  struct fake_message *m = (struct fake_message *)opaque;
  if (length)
    *length = 0;
  if (type == MIPC_T_RESULT) {
    if (is("missing_result"))
      return NULL;
    return number(m, is("modem_failure") ? 1 : 0, is("short_result") ? 1 : 4,
                  length);
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_ID) {
    if (is("missing_cid"))
      return NULL;
    return number(m, m->cid + (is("wrong_cid") ? 1 : 0), 1, length);
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_APN) {
    static char apn[101];
    memset(apn, 0, sizeof(apn));
    if (is("recover") || (is("apn_absent_after_recover") && m->sample == 1)) {
      strcpy(apn, m->sample == 1 ? "old.example" : "new.example");
      *length = 100;
    } else if (is("apn_padded")) {
      memcpy(apn, "lab.example\0ignored-padding", 27);
      *length = 100;
    } else if (is("apn_unterminated")) {
      memcpy(apn, "lab.example", 11);
      *length = 11;
    } else if (is("apn_empty")) {
      *length = 0;
    } else if (is("apn_overlong")) {
      *length = 101;
    } else if (is("apn_unsafe")) {
      strcpy(apn, "bad\".example");
      *length = 100;
    } else {
      return NULL;
    }
    return apn;
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_INTERFACE_ID)
    return number(m, m->sample == 3 ? 4 : 3, is("short_interface") ? 1 : 4,
                  length);
  if (type == MIPC_DATA_GET_CALL_CNF_T_PDP_TYPE)
    return number(m, ipv4_only(m->sample) ? 1 : (ipv6_only(m->sample) ? 2 : 3), 1, length);
  if (type == MIPC_DATA_GET_CALL_CNF_T_MTU_V4) {
    if (is("optional_absent"))
      return NULL;
    return number(m, is("zero_mtu") ? 0 : (is("bad_mtu4") ? 1 : 1500), 4,
                  length);
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_MTU_V6) {
    if (is("optional_absent"))
      return NULL;
    return number(m, is("zero_mtu") ? 0 : (is("bad_mtu6") ? 1200 : 1500), 4,
                  length);
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_V4_COUNT ||
      type == MIPC_DATA_GET_CALL_CNF_T_V6_COUNT ||
      type == MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT ||
      type == MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT) {
    if ((ipv4_only(m->sample) && (type == MIPC_DATA_GET_CALL_CNF_T_V6_COUNT || type == MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT)) ||
        (ipv6_only(m->sample) && (type == MIPC_DATA_GET_CALL_CNF_T_V4_COUNT || type == MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT))) return NULL;
    if (is("missing_count") && type == MIPC_DATA_GET_CALL_CNF_T_V6_COUNT)
      return NULL;
    unsigned n = is("empty") ? 0 : 1;
    if (is("count_overflow") && type == MIPC_DATA_GET_CALL_CNF_T_V4_COUNT)
      n = 5;
    return number(m, n, 1, length);
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_V4_0 ||
      type == MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0 ||
      type == MIPC_DATA_GET_CALL_CNF_T_GW_V4) {
    if (ipv6_only(m->sample)) return NULL;
    if (type == MIPC_DATA_GET_CALL_CNF_T_V4_0 && is("missing_address"))
      return NULL;
    if (is("optional_absent") && type == MIPC_DATA_GET_CALL_CNF_T_GW_V4)
      return NULL;
    const uint8_t first[4] = {192, 0, 2, 10}, second[4] = {198, 51, 100, 20},
                  dns[4] = {192, 0, 2, 53}, gateway[4] = {192, 0, 2, 1};
    const uint8_t *source =
        type == MIPC_DATA_GET_CALL_CNF_T_V4_0
            ? (m->sample == 3 ? second : first)
            : (type == MIPC_DATA_GET_CALL_CNF_T_GW_V4 ? gateway : dns);
    memcpy(m->storage + 1, source, 4);
    unsigned n = 4;
    if ((is("short_address") && type == MIPC_DATA_GET_CALL_CNF_T_V4_0) ||
        (is("short_dns") && type == MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0) ||
        (is("short_gateway") && type == MIPC_DATA_GET_CALL_CNF_T_GW_V4))
      n = 3;
    if (is("long_address") && type == MIPC_DATA_GET_CALL_CNF_T_V4_0)
      n = 5;
    if (length)
      *length = n;
    return m->storage + 1;
  }
  if (type == MIPC_DATA_GET_CALL_CNF_T_V6_0 ||
      type == MIPC_DATA_GET_CALL_CNF_T_DNS_V6_0 ||
      type == MIPC_DATA_GET_CALL_CNF_T_GW_V6) {
    if (ipv4_only(m->sample) && !(is("orphan_v6") && type == MIPC_DATA_GET_CALL_CNF_T_V6_0) && !(is("retail_dns_orphan") && type == MIPC_DATA_GET_CALL_CNF_T_DNS_V6_0)) return NULL;
    if (is("optional_absent") && type == MIPC_DATA_GET_CALL_CNF_T_GW_V6)
      return NULL;
    memset(m->storage, 0, 32);
    m->storage[1] = 0x20;
    m->storage[2] = 0x01;
    m->storage[3] = 0x0d;
    m->storage[4] = 0xb8;
    m->storage[16] = m->sample == 3 ? 0x20 : 0x10;
    if (length)
      *length = is("partial_malformed") ? 15 : 16;
    return m->storage + 1;
  }
  return NULL;
}
