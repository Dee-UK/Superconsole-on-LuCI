/* Owned modem operations. No Linux interface, route, firewall or DNS policy. */
#include "session.h"
#include <string.h>
#include <strings.h>

/* TS23.003: network may append the operator identifier to the configured NI. */
static bool apn_matches(const char *requested, const char *reported) {
  if (!strcasecmp(requested, reported)) return true;
  size_t n = strlen(requested);
  if (strlen(reported) != n + 19 || strncasecmp(requested, reported, n)) return false;
  const char *s = reported + n;
  if (strncasecmp(s, ".mnc", 4) || strncasecmp(s+7, ".mcc", 4) || strcasecmp(s+14, ".gprs")) return false;
  for (unsigned i = 4; i <= 6; i++)
    if (s[i] < '0' || s[i] > '9' || s[i+7] < '0' || s[i+7] > '9') return false;
  return true;
}

static bool scalar(struct sc_api *a, mipc_msg_t *m, uint16_t t, void *v,
                   uint16_t width) {
  uint16_t n = 0;
  const void *p = a->mipc_msg_get_val_ptr(m, t, &n);
  if (!p || n != width) return false;
  memcpy(v, p, n);
  return true;
}
static const char *result(struct sc_api *a, mipc_msg_t *reply) {
  uint32_t code;
  if (!reply) return "reply_unavailable";
  if (!scalar(a, reply, MIPC_T_RESULT, &code, 4)) return "malformed_result";
  if (code == MIPC_RESULT_SUCCESS) return NULL;
  fprintf(stderr, "MIPC_MODEM_RESULT code=%u\n", code);
  return "modem_failure";
}
static mipc_msg_t *exchange(struct sc_api *a, mipc_msg_t *request, unsigned ms) {
  a->mipc_msg_set_timeout_once(ms);
  mipc_msg_t *reply = a->mipc_msg_sync_timeout(request);
  a->mipc_msg_deinit(request);
  return reply;
}
static bool add(struct sc_api *a, mipc_msg_t *m, uint16_t t, unsigned n,
                const void *v) {
  return a->mipc_msg_add_tlv(m, t, n, v) == MIPC_MSG_API_RESULT_SUCCESS;
}
void sc_diagnostics_get(struct sc_api *a, struct sc_diagnostics *out) {
  memset(out, 0, sizeof(*out));
  out->read = true;
  mipc_msg_t *q = a->mipc_msg_init(MIPC_NW_GET_PS_REQ, MIPC_MSG_PS0);
  mipc_msg_t *r = q ? exchange(a, q, 3000) : NULL;
  out->ps_error = q ? result(a, r) : "request_allocation";
  if (!out->ps_error) {
    uint16_t n = 0;
    void *p = a->mipc_msg_get_val_ptr(r, MIPC_NW_GET_PS_CNF_T_TACH, &n);
    if (p && n == 1) { out->has_tach = true; memcpy(&out->tach, p, 1); }
    else if (p || n) out->ps_error = "malformed_ps";
    n = 0; p = a->mipc_msg_get_val_ptr(r, MIPC_NW_GET_PS_CNF_T_REG_INFO, &n);
    out->registration_bytes = n;
    if (p && n == sizeof(mipc_nw_ps_reg_info_struct4)) {
      mipc_nw_ps_reg_info_struct4 info;
      memcpy(&info, p, sizeof(info));
      out->has_reg = true; out->registration = info.stat;
      out->registration_rat = info.rat; out->denial = info.reason_for_denial;
    }
    /* Unknown struct revisions stay unknown; do not guess offsets. */
    if (out->ps_error) out->has_tach = out->has_reg = false;
  }
  if (r) a->mipc_msg_deinit(r);
  q = a->mipc_msg_init(MIPC_NW_GET_IA_STATUS_REQ, MIPC_MSG_PS0);
  r = q ? exchange(a, q, 3000) : NULL;
  out->ia_error = q ? result(a, r) : "request_allocation";
  if (!out->ia_error) {
    uint16_t n = 0;
    const unsigned char *p = a->mipc_msg_get_val_ptr(r, MIPC_NW_GET_IA_STATUS_CNF_T_APN, &n);
    if (p && n <= MIPC_MAX_APN_LEN) {
      unsigned i = 0;
      for (; i < n && p[i]; i++) {
        if (!((p[i] >= 'a' && p[i] <= 'z') || (p[i] >= 'A' && p[i] <= 'Z') ||
              (p[i] >= '0' && p[i] <= '9') || p[i] == '.' || p[i] == '-' || p[i] == '_')) {
          out->ia_error = "malformed_ia"; break;
        }
        out->apn[i] = (char)p[i];
      }
      out->apn[i] = 0; out->has_apn = out->ia_error == NULL;
    } else if (p || n) out->ia_error = "malformed_ia";
    struct { uint16_t field; void *value; uint16_t width; bool *has; } optional[] = {
      {MIPC_NW_GET_IA_STATUS_CNF_T_RAT, &out->rat, 1, &out->has_rat},
      {MIPC_NW_GET_IA_STATUS_CNF_T_PDP_TYPE, &out->pdp, 1, &out->has_pdp},
      {MIPC_NW_GET_IA_STATUS_CNF_T_AUTH_TYPE, &out->auth, 1, &out->has_auth},
      {MIPC_NW_GET_IA_STATUS_CNF_T_CAUSE, &out->cause, 4, &out->has_cause}};
    for (unsigned i = 0; i < sizeof(optional)/sizeof(optional[0]); i++) {
      n = 0; p = a->mipc_msg_get_val_ptr(r, optional[i].field, &n);
      if (p && n == optional[i].width) {
        memcpy(optional[i].value, p, n); *optional[i].has = true;
      } else if (p || n) out->ia_error = "malformed_ia";
    }
    /* Inspect presence only, directly in the bounded reply. Never copy, log or
     * emit credential contents. An omitted field is unknown, not an empty one. */
    const uint16_t credential_fields[] = {MIPC_NW_GET_IA_STATUS_CNF_T_USERID, MIPC_NW_GET_IA_STATUS_CNF_T_PASSWORD};
    const uint16_t limits[] = {MIPC_MAX_USERID_LEN, MIPC_MAX_PASSWORD_LEN};
    bool both_present = true;
    for (unsigned i = 0; i < 2; i++) {
      n = 0; p = a->mipc_msg_get_val_ptr(r, credential_fields[i], &n);
      if (!p || n > limits[i]) { both_present = false; continue; }
      if (n && p[0]) out->credentials_set = out->has_credential_presence = true;
    }
    if (both_present) out->has_credential_presence = true;
    if (out->ia_error) out->has_apn = out->has_pdp = out->has_rat = out->has_auth = out->has_cause = out->has_credential_presence = false;
  }
  if (r) a->mipc_msg_deinit(r);
}
static void optional_number(FILE *out, const char *name, bool has, unsigned value) {
  fprintf(out, ",\"%s\":", name);
  if (has) fprintf(out, "%u", value); else fputs("null", out);
}
void sc_diagnostics_emit(FILE *out, const struct sc_diagnostics *d) {
  fprintf(out, "{\"read\":%s,\"ps_error\":", d->read ? "true" : "false");
  if (d->ps_error) fprintf(out, "\"%s\"", d->ps_error); else fputs("null", out);
  optional_number(out, "packet_attach", d->has_tach, d->tach);
  optional_number(out, "registration", d->has_reg, d->registration);
  optional_number(out, "registration_rat", d->has_reg, d->registration_rat);
  optional_number(out, "registration_denial", d->has_reg, d->denial);
  optional_number(out, "registration_payload_bytes", d->registration_bytes != 0, d->registration_bytes);
  fputs(",\"ia_error\":", out);
  if (d->ia_error) fprintf(out, "\"%s\"", d->ia_error); else fputs("null", out);
  fputs(",\"initial_apn\":", out);
  if (d->has_apn) fprintf(out, "\"%s\"", d->apn); else fputs("null", out);
  optional_number(out, "initial_pdp", d->has_pdp, d->pdp);
  optional_number(out, "initial_rat", d->has_rat, d->rat);
  optional_number(out, "initial_auth", d->has_auth, d->auth);
  fputs(",\"initial_credentials_set\":", out);
  fputs(d->has_credential_presence ? (d->credentials_set ? "true" : "false") : "null", out);
  optional_number(out, "attach_cause", d->has_cause, d->cause);
  fputc('}', out);
}
const char *sc_data_config_get(struct sc_api *a, struct sc_data_config *out) {
  static const uint16_t fields[] = {
    MIPC_DATA_GET_CONFIG_CNF_T_MOBILE_DATA, MIPC_DATA_GET_CONFIG_CNF_T_DATA_ROAMING,
    MIPC_DATA_GET_CONFIG_CNF_T_VOLTE, MIPC_DATA_GET_CONFIG_CNF_T_IMS_TEST_MODE,
    MIPC_DATA_GET_CONFIG_CNF_T_DATA_DOMESTIC_ROAMING,
    MIPC_DATA_GET_CONFIG_CNF_T_DATA_INTERNATIONAL_ROAMING};
  memset(out, 0, sizeof(*out));
  mipc_msg_t *q = a->mipc_msg_init(MIPC_DATA_GET_CONFIG_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  mipc_msg_t *r = exchange(a, q, 5000);
  const char *error = result(a, r);
  struct sc_data_config value = {0};
  if (!error) for (unsigned i = 0; i < 6; i++) {
    uint16_t width = 0;
    const void *p = a->mipc_msg_get_val_ptr(r, fields[i], &width);
    if (!p) { if (width || i == 0) error = "malformed_data_config"; }
    else if (width != 1 || *(const uint8_t *)p > MIPC_DATA_CONFIG_TYPE_NO_CHANGE)
      error = "malformed_data_config";
    else { value.present[i] = true; value.value[i] = *(const uint8_t *)p; }
  }
  if (r) a->mipc_msg_deinit(r);
  if (!error) *out = value;
  return error;
}
static const char *prepare_data(struct sc_api *a, struct sc_session_result *out) {
  const char *error = sc_data_config_get(a, &out->data_before);
  if (error) return error;
  out->data_after = out->data_before;
  if (out->data_before.value[0] != MIPC_DATA_CONFIG_TYPE_ENABLE) {
    static const uint16_t fields[] = {
      MIPC_DATA_SET_CONFIG_REQ_T_MOBILE_DATA, MIPC_DATA_SET_CONFIG_REQ_T_DATA_ROAMING,
      MIPC_DATA_SET_CONFIG_REQ_T_VOLTE, MIPC_DATA_SET_CONFIG_REQ_T_IMS_TEST_MODE,
      MIPC_DATA_SET_CONFIG_REQ_T_DATA_DOMESTIC_ROAMING,
      MIPC_DATA_SET_CONFIG_REQ_T_DATA_INTERNATIONAL_ROAMING};
    mipc_msg_t *q = a->mipc_msg_init(MIPC_DATA_SET_CONFIG_REQ, MIPC_MSG_PS0);
    if (!q) return "request_allocation";
    for (unsigned i = 0; i < 6; i++) {
      uint8_t value = i ? MIPC_DATA_CONFIG_TYPE_NO_CHANGE : MIPC_DATA_CONFIG_TYPE_ENABLE;
      if (!add(a, q, fields[i], 1, &value)) {
        a->mipc_msg_deinit(q); return "request_encoding";
      }
    }
    mipc_msg_t *r = exchange(a, q, 10000);
    error = result(a, r);
    if (r) a->mipc_msg_deinit(r);
    if (error) return error;
    error = sc_data_config_get(a, &out->data_after);
    if (error) return error;
    if (out->data_after.value[0] != MIPC_DATA_CONFIG_TYPE_ENABLE)
      return "mobile_data_not_enabled";
    for (unsigned i = 1; i < 6; i++)
      if (out->data_before.present[i] && out->data_after.present[i] &&
          out->data_before.value[i] != out->data_after.value[i])
        return "unrequested_modem_policy_change";
  }
  out->data_config_enabled = true;
  /* Select the already-owned PS0 for data. Presence of CLEAR (even zero)
   * would revoke permission, so this request deliberately has no TLVs. */
  mipc_msg_t *q = a->mipc_msg_init(MIPC_DATA_SET_DATA_ALLOW_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  mipc_msg_t *r = exchange(a, q, 10000);
  error = result(a, r);
  if (r) a->mipc_msg_deinit(r);
  out->data_allow_acknowledged = error == NULL;
  return error;
}
const char *sc_radio_get(struct sc_api *a, struct sc_radio *out) {
  memset(out, 0, sizeof(*out));
  mipc_msg_t *q = a->mipc_msg_init(MIPC_NW_GET_RADIO_STATE_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  mipc_msg_t *r = exchange(a, q, 5000);
  const char *error = result(a, r);
  struct sc_radio value = {0};
  if (!error &&
      (!scalar(a, r, MIPC_NW_GET_RADIO_STATE_CNF_T_SW_STATE, &value.software, 1) ||
       !scalar(a, r, MIPC_NW_GET_RADIO_STATE_CNF_T_HW_STATE, &value.hardware, 1) ||
       value.software > 1 || value.hardware > 1)) error = "malformed_radio";
  if (r) a->mipc_msg_deinit(r);
  if (!error) *out = value;
  return error;
}
const char *sc_radio_on(struct sc_api *a, struct sc_radio *out) {
  const char *error = sc_radio_get(a, out);
  if (error) return error;
  /* A hardware-off state is an interlock, never a software default. */
  if (!out->hardware) return "hardware_radio_off";
  if (out->software) return NULL;
  mipc_msg_t *q = a->mipc_msg_init(MIPC_NW_SET_RADIO_STATE_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  uint8_t on = MIPC_NW_RADIO_STATE_ON;
  if (!add(a, q, MIPC_NW_SET_RADIO_STATE_REQ_T_SW_STATE, 1, &on)) {
    a->mipc_msg_deinit(q); return "request_encoding";
  }
  mipc_msg_t *r = exchange(a, q, 10000);
  error = result(a, r);
  if (r) a->mipc_msg_deinit(r);
  if (error) { memset(out, 0, sizeof(*out)); return error; }
  error = sc_radio_get(a, out);
  if (!error && (!out->hardware || !out->software)) error = "radio_not_on";
  return error;
}
const char *sc_disconnect(struct sc_api *a, uint8_t cid) {
  if (cid > 7) return "invalid_cid";
  mipc_msg_t *q = a->mipc_msg_init(MIPC_DATA_DEACT_CALL_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  /* OpenWrt releases its AP data call, not the network's last attached PDN.
   * Use the SDK's explicit local-release reason rather than its unspecified
   * default. The real confirmation must still succeed; no error exemption. */
  uint8_t reason = MIPC_DEACT_REASON_ENUM_DEACT_FORCE_TO_LOCAL_RELEASE;
  if (!add(a, q, MIPC_DATA_DEACT_CALL_REQ_T_ID, 1, &cid) ||
      !add(a, q, MIPC_DATA_DEACT_CALL_REQ_T_DEACT_REASON, 1, &reason)) {
    a->mipc_msg_deinit(q); return "request_encoding";
  }
  mipc_msg_t *r = exchange(a, q, 10000);
  const char *error = result(a, r);
  if (r) a->mipc_msg_deinit(r);
  return error;
}
const char *sc_connect(struct sc_api *a, const struct sc_connection_profile *profile,
                          struct sc_session_result *out) {
  memset(out, 0, sizeof(*out));
  const char *apn = profile->apn;
  uint8_t auth = profile->auth, pdp = profile->pdp, roaming = profile->roaming;
  size_t n = strnlen(apn, sizeof(profile->apn));
  if (!n || n > MIPC_MAX_APN_LEN ||
      strspn(apn, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_") != n)
    return "invalid_apn";
  if (auth > MIPC_APN_AUTH_TYPE_PAP_OR_CHAP) return "unsupported_auth";
  if (pdp < 1 || pdp > 3 || roaming < 1 || roaming > 3) return "unsupported_pdp";
  if (strnlen(profile->username, sizeof(profile->username)) >= sizeof(profile->username) ||
      strnlen(profile->password, sizeof(profile->password)) >= sizeof(profile->password) ||
      (!auth && (profile->username[0] || profile->password[0]))) return "invalid_credentials";
  const char *error = sc_radio_on(a, &out->radio);
  if (error) return error;
  error = prepare_data(a, out);
  if (error) return error;
  mipc_msg_t *q = a->mipc_msg_init(MIPC_DATA_ACT_CALL_REQ, MIPC_MSG_PS0);
  if (!q) return "request_allocation";
  /* Actual SDK wire widths. Zero-fill fixed strings; never read beyond APN. */
  char fixed_apn[MIPC_MAX_APN_LEN] = {0};
  memcpy(fixed_apn, apn, n);
  char user[MIPC_MAX_USERID_LEN] = {0}, password[MIPC_MAX_PASSWORD_LEN] = {0};
  memcpy(user, profile->username, strlen(profile->username));
  memcpy(password, profile->password, strlen(profile->password));
  /* A single-family request must never be silently changed to the other. */
  uint8_t fallback = pdp != MIPC_APN_PDP_TYPE_IPV6 ?
      MIPC_DATA_FALLBACK_TYPE_IPV4_FIRST : MIPC_DATA_FALLBACK_TYPE_DISABLE;
  uint32_t type = MIPC_APN_TYPE_DEFAULT, bearer = SC_DATA_BEARER_DEFAULT;
  if (!add(a, q, MIPC_DATA_ACT_CALL_REQ_T_APN, sizeof(fixed_apn), fixed_apn) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_APN_TYPE, 4, &type) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_PDP_TYPE, 1, &pdp) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_ROAMING_TYPE, 1, &roaming) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_AUTH_TYPE, 1, &auth) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_USERID, sizeof(user), user) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_PASSWORD, sizeof(password), password) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_IPV4V6_FALLBACK, 1, &fallback) ||
      !add(a, q, MIPC_DATA_ACT_CALL_REQ_T_BEARER_BITMASK, 4, &bearer)) {
    a->mipc_msg_deinit(q); return "request_encoding";
  }
  mipc_msg_t *r = exchange(a, q, 30000);
  if (r) out->has_activation_result = scalar(a, r, MIPC_T_RESULT, &out->activation_result, 4);
  error = result(a, r);
  uint8_t cid = 255;
  uint32_t interface_id = UINT32_MAX;
  if (!error) {
    if (!scalar(a, r, MIPC_DATA_ACT_CALL_CNF_T_ID, &cid, 1) || cid > 7)
      error = "malformed_activation";
    else {
      /* A known accepted CID still needs cleanup if later metadata is bad. */
      out->activated = true;
      out->activated_cid = cid;
      if (!scalar(a, r, MIPC_DATA_ACT_CALL_CNF_T_INTERFACE_ID, &interface_id, 4) ||
          interface_id > 20) error = "malformed_activation";
    }
  }
  if (r) a->mipc_msg_deinit(r);
  if (error) goto cleanup; /* Timeout means uncertain; caller must not retry. */
  error = sc_observe(a, cid, 5000, &out->facts);
  if (!error) {
    out->profile_observed = true;
    out->profile_apn_matches = out->facts.has_apn && apn_matches(apn, out->facts.apn);
    out->profile_pdp_matches = out->facts.pdp >= 1 && out->facts.pdp <= 3 &&
      ((out->facts.pdp & pdp) || (out->facts.pdp & roaming));
    out->profile_interface_matches = out->facts.interface_id == interface_id;
    out->observed_pdp = out->facts.pdp;
    out->observed_interface = out->facts.interface_id;
    out->activated_interface = interface_id;
  }
  if (!error &&
      (!out->profile_apn_matches || !out->profile_pdp_matches || !out->profile_interface_matches ||
       (out->facts.pdp == 1 && out->facts.v4.count != 1) ||
       (out->facts.pdp == 2 && out->facts.v6.count == 0) ||
       (out->facts.v4.count == 0 && out->facts.v6.count == 0))) error = "session_profile_mismatch";
  if (!error) return NULL;
cleanup:
  memset(&out->facts, 0, sizeof(out->facts));
  if (out->activated) {
    out->cleanup_attempted = true;
    out->cleanup_confirmed = sc_disconnect(a, cid) == NULL;
  }
  sc_diagnostics_get(a, &out->diagnostic);
  return error;
}
