#include "observer.h"
#include <arpa/inet.h>
#include <string.h>

_Static_assert(sizeof(mipc_data_v4_addr_struct4) == 4,
               "unexpected v4 API layout");
_Static_assert(sizeof(mipc_data_v6_addr_struct4) == 16,
               "unexpected v6 API layout");
_Static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__,
               "MIPC reference requires little endian");

static bool scalar(struct sc_api *a, mipc_msg_t *m, uint16_t type, void *out,
                   uint16_t width) {
  uint16_t n = 0;
  void *p = a->mipc_msg_get_val_ptr(m, type, &n);
  if (!p || n != width)
    return false;
  memcpy(out, p, n);
  return true;
}
static bool addresses(struct sc_api *a, mipc_msg_t *m, uint16_t count_type,
                      const uint16_t types[4], unsigned width,
                      struct sc_addresses *out, bool inactive_family) {
  uint8_t count = 0;
  uint16_t length = 0;
  void *value = a->mipc_msg_get_val_ptr(m, count_type, &length);
  if (!value) {
    /* Retail IPv4 replies omit the entire IPv6 family (and conversely).
     * Never turn a missing active-family count or orphan address into empty. */
    if (!inactive_family || length)
      return false;
    for (unsigned i = 0; i < 4; i++) {
      length = 0;
      if (a->mipc_msg_get_val_ptr(m, types[i], &length) || length)
        return false;
    }
    out->width = width;
    return true;
  }
  if (length != 1)
    return false;
  memcpy(&count, value, 1);
  if (count > 4)
    return false;
  out->count = count;
  out->width = width;
  for (unsigned i = 0; i < count; i++)
    if (!scalar(a, m, types[i], out->values[i], width))
      return false;
  return true;
}
static bool optional(struct sc_api *a, mipc_msg_t *m, uint16_t type, void *out,
                     uint16_t width, bool *present) {
  uint16_t n = 0;
  void *p = a->mipc_msg_get_val_ptr(m, type, &n);
  *present = p != NULL;
  if (!p)
    return n == 0;
  if (n != width)
    return false;
  memcpy(out, p, n);
  return true;
}
static bool apn(struct sc_api *a, mipc_msg_t *m, struct sc_facts *out) {
  uint16_t n = 0;
  const unsigned char *p =
      a->mipc_msg_get_val_ptr(m, MIPC_DATA_GET_CALL_CNF_T_APN, &n);
  if (!p)
    return n == 0;
  if (n > MIPC_MAX_APN_LEN)
    return false;
  size_t i = 0;
  /* SDK callers may send a fixed 100-byte string buffer. Only the bounded
   * effective C string is an APN; never emit padding beyond its first NUL. */
  for (; i < n && p[i]; i++) {
    unsigned char c = p[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
          (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_'))
      return false;
    out->apn[i] = (char)c;
  }
  out->apn[i] = 0;
  out->has_apn = true;
  return true;
}
const char *sc_observe(struct sc_api *a, uint8_t cid, unsigned timeout,
                       struct sc_facts *out) {
  static const uint16_t v4[] = {
      MIPC_DATA_GET_CALL_CNF_T_V4_0, MIPC_DATA_GET_CALL_CNF_T_V4_1,
      MIPC_DATA_GET_CALL_CNF_T_V4_2, MIPC_DATA_GET_CALL_CNF_T_V4_3};
  static const uint16_t v6[] = {
      MIPC_DATA_GET_CALL_CNF_T_V6_0, MIPC_DATA_GET_CALL_CNF_T_V6_1,
      MIPC_DATA_GET_CALL_CNF_T_V6_2, MIPC_DATA_GET_CALL_CNF_T_V6_3};
  static const uint16_t d4[] = {
      MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0, MIPC_DATA_GET_CALL_CNF_T_DNS_V4_1,
      MIPC_DATA_GET_CALL_CNF_T_DNS_V4_2, MIPC_DATA_GET_CALL_CNF_T_DNS_V4_3};
  static const uint16_t d6[] = {
      MIPC_DATA_GET_CALL_CNF_T_DNS_V6_0, MIPC_DATA_GET_CALL_CNF_T_DNS_V6_1,
      MIPC_DATA_GET_CALL_CNF_T_DNS_V6_2, MIPC_DATA_GET_CALL_CNF_T_DNS_V6_3};
  memset(out, 0, sizeof(*out));
  struct sc_facts f = {0};
  mipc_msg_t *request = a->mipc_msg_init(MIPC_DATA_GET_CALL_REQ, MIPC_MSG_PS0);
  if (!request)
    return "request_allocation";
  if (a->mipc_msg_add_tlv(request, MIPC_DATA_GET_CALL_REQ_T_ID, 1, &cid) !=
      MIPC_MSG_API_RESULT_SUCCESS) {
    a->mipc_msg_deinit(request);
    return "request_encoding";
  }
  a->mipc_msg_set_timeout_once(timeout);
  mipc_msg_t *reply = a->mipc_msg_sync_timeout(request);
  a->mipc_msg_deinit(request);
  if (!reply)
    return "reply_unavailable";
  if (a->trace_widths) {
    const uint16_t fields[] = {
      MIPC_T_RESULT, MIPC_DATA_GET_CALL_CNF_T_ID, MIPC_DATA_GET_CALL_CNF_T_APN,
      MIPC_DATA_GET_CALL_CNF_T_INTERFACE_ID, MIPC_DATA_GET_CALL_CNF_T_PDP_TYPE,
      MIPC_DATA_GET_CALL_CNF_T_V4_COUNT, MIPC_DATA_GET_CALL_CNF_T_V4_0,
      MIPC_DATA_GET_CALL_CNF_T_V6_COUNT, MIPC_DATA_GET_CALL_CNF_T_V6_0,
      MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT, MIPC_DATA_GET_CALL_CNF_T_DNS_V4_0,
      MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT, MIPC_DATA_GET_CALL_CNF_T_DNS_V6_0,
      MIPC_DATA_GET_CALL_CNF_T_GW_V4, MIPC_DATA_GET_CALL_CNF_T_GW_V6,
      MIPC_DATA_GET_CALL_CNF_T_MTU_V4, MIPC_DATA_GET_CALL_CNF_T_MTU_V6
    };
    for (unsigned i = 0; i < sizeof(fields) / sizeof(fields[0]); i++) {
      uint16_t width = 0;
      void *value = a->mipc_msg_get_val_ptr(reply, fields[i], &width);
      fprintf(stderr, "MIPC_REPLY_TLV type=%u present=%u width=%u\n",
              fields[i], value != NULL, width);
    }
  }
  const char *error = "malformed_reply";
  uint32_t result = 0;
  if (!scalar(a, reply, MIPC_T_RESULT, &result, 4))
    goto done;
  if (result != MIPC_RESULT_SUCCESS) {
    error = "modem_failure";
    goto done;
  }
  if (!scalar(a, reply, MIPC_DATA_GET_CALL_CNF_T_ID, &f.cid, 1) ||
      f.cid != cid ||
      !scalar(a, reply, MIPC_DATA_GET_CALL_CNF_T_INTERFACE_ID, &f.interface_id,
              4) ||
      !scalar(a, reply, MIPC_DATA_GET_CALL_CNF_T_PDP_TYPE, &f.pdp, 1))
    goto done;
  if (!addresses(a, reply, MIPC_DATA_GET_CALL_CNF_T_V4_COUNT, v4, 4, &f.v4,
                 f.pdp == MIPC_APN_PDP_TYPE_IPV6) ||
      !addresses(a, reply, MIPC_DATA_GET_CALL_CNF_T_V6_COUNT, v6, 16, &f.v6,
                 f.pdp == MIPC_APN_PDP_TYPE_IPV4) ||
      !addresses(a, reply, MIPC_DATA_GET_CALL_CNF_T_DNS_V4_COUNT, d4, 4,
                 &f.dns4, f.pdp == MIPC_APN_PDP_TYPE_IPV6) ||
      !addresses(a, reply, MIPC_DATA_GET_CALL_CNF_T_DNS_V6_COUNT, d6, 16,
                 &f.dns6, f.pdp == MIPC_APN_PDP_TYPE_IPV4))
    goto done;
  if (!optional(a, reply, MIPC_DATA_GET_CALL_CNF_T_GW_V4, f.gateway4, 4,
                &f.has_gateway4) ||
      !optional(a, reply, MIPC_DATA_GET_CALL_CNF_T_GW_V6, f.gateway6, 16,
                &f.has_gateway6) ||
      !optional(a, reply, MIPC_DATA_GET_CALL_CNF_T_MTU_V4, &f.mtu4, 4,
                &f.has_mtu4) ||
      !optional(a, reply, MIPC_DATA_GET_CALL_CNF_T_MTU_V6, &f.mtu6, 4,
                &f.has_mtu6))
    goto done;
  /* A zero MTU is the API's unspecified value, not a tiny configured MTU. */
  if (f.has_mtu4 && f.mtu4 == 0)
    f.has_mtu4 = false;
  if (f.has_mtu6 && f.mtu6 == 0)
    f.has_mtu6 = false;
  if ((f.has_mtu4 && (f.mtu4 < 576 || f.mtu4 > 65535)) ||
      (f.has_mtu6 && (f.mtu6 < 1280 || f.mtu6 > 65535)))
    goto done;
  if (!apn(a, reply, &f))
    goto done;
  *out = f;
  error = NULL;
done:
  a->mipc_msg_deinit(reply);
  return error;
}
static void ip(FILE *out, unsigned width, const uint8_t *bytes) {
  char text[INET6_ADDRSTRLEN];
  if (inet_ntop(width == 4 ? AF_INET : AF_INET6, bytes, text, sizeof(text)))
    fprintf(out, "\"%s\"", text);
  else
    fputs("null", out);
}
static void array(FILE *out, const struct sc_addresses *a) {
  fputc('[', out);
  for (unsigned i = 0; i < a->count; i++) {
    if (i)
      fputc(',', out);
    ip(out, a->width, a->values[i]);
  }
  fputc(']', out);
}
void sc_emit(FILE *out, unsigned sequence, uint8_t cid, const char *error,
             const struct sc_facts *f) {
  fprintf(out,
          "{\"schema\":1,\"sequence\":%u,\"requested_cid\":%u,\"hardware_"
          "qualified\":false,\"host_network_owner\":\"openwrt\",\"state\":\"%"
          "s\",\"error\":",
          sequence, cid, error ? "unavailable" : "reported");
  if (error)
    fprintf(out, "\"%s\"", error);
  else
    fputs("null", out);
  fputs(",\"facts\":", out);
  if (error) {
    fputs("null}\n", out);
    fflush(out);
    return;
  }
  fprintf(out,
          "{\"cid\":%u,\"interface_id\":%u,\"pdp_type\":%u,\"apn\":", f->cid,
          f->interface_id, f->pdp);
  if (f->has_apn)
    fprintf(out, "\"%s\"", f->apn);
  else
    fputs("null", out);
  fputs(",\"ipv4\":", out);
  array(out, &f->v4);
  fputs(",\"ipv6\":", out);
  array(out, &f->v6);
  fputs(",\"dns4\":", out);
  array(out, &f->dns4);
  fputs(",\"dns6\":", out);
  array(out, &f->dns6);
  fputs(",\"gateway4\":", out);
  if (f->has_gateway4)
    ip(out, 4, f->gateway4);
  else
    fputs("null", out);
  fputs(",\"gateway6\":", out);
  if (f->has_gateway6)
    ip(out, 16, f->gateway6);
  else
    fputs("null", out);
  fputs(",\"mtu4\":", out);
  if (f->has_mtu4)
    fprintf(out, "%u", f->mtu4);
  else
    fputs("null", out);
  fputs(",\"mtu6\":", out);
  if (f->has_mtu6)
    fprintf(out, "%u", f->mtu6);
  else
    fputs("null", out);
  /* Derive only the interface identity. The SDK routing sample learns the
   * usable global prefix and router through RA; this is not a delegated /64. */
  fputs(",\"ipv6_ifaceid\":", out);
  uint8_t identity[16] = {0}, linklocal[16] = {0xfe, 0x80};
  bool nonzero = false;
  if (f->v6.count) {
    memcpy(identity + 8, f->v6.values[0] + 8, 8);
    memcpy(linklocal + 8, identity + 8, 8);
    for (unsigned i = 8; i < 16; i++) nonzero |= identity[i] != 0;
  }
  if (nonzero) ip(out, 16, identity); else fputs("null", out);
  fputs(",\"ipv6_linklocal\":", out);
  if (nonzero) ip(out, 16, linklocal); else fputs("null", out);
  /* GET_CALL does not establish prefix lengths, Linux names or connectivity. */
  fputs(",\"prefix4\":null,\"prefix6\":null,\"ifname\":null}}\n", out);
  fflush(out);
}
