#ifndef SC_ER701_SESSION_H
#define SC_ER701_SESSION_H
#include "observer.h"
/* SDK mipc-wan-cli MIPC_DFLT_BEARER_BITMASK; zero is not this default. */
#define SC_DATA_BEARER_DEFAULT UINT32_C(0xfffdffff)
struct sc_connection_profile {
  char apn[MIPC_MAX_APN_LEN + 1];
  uint8_t pdp, roaming, auth;
  char username[MIPC_MAX_USERID_LEN], password[MIPC_MAX_PASSWORD_LEN];
};
struct sc_radio { uint8_t software, hardware; };
struct sc_data_config { uint8_t value[6]; bool present[6]; };
struct sc_diagnostics {
  bool read;
  const char *ps_error, *ia_error;
  bool has_tach, has_reg, has_apn, has_pdp, has_rat, has_auth, has_cause;
  bool has_credential_presence, credentials_set;
  uint8_t tach, registration, pdp, rat, auth;
  uint16_t registration_bytes, registration_rat, denial;
  uint32_t cause;
  char apn[MIPC_MAX_APN_LEN + 1];
};
struct sc_session_result {
  struct sc_radio radio;
  struct sc_facts facts;
  bool activated, cleanup_attempted, cleanup_confirmed;
  uint8_t activated_cid;
  struct sc_data_config data_before, data_after;
  bool data_config_enabled, data_allow_acknowledged;
  struct sc_diagnostics diagnostic;
  bool has_activation_result;
  uint32_t activation_result;
  bool profile_observed, profile_apn_matches, profile_pdp_matches, profile_interface_matches;
  uint8_t observed_pdp;
  uint32_t observed_interface, activated_interface;
};
void sc_diagnostics_get(struct sc_api *, struct sc_diagnostics *);
void sc_diagnostics_emit(FILE *, const struct sc_diagnostics *);
const char *sc_data_config_get(struct sc_api *, struct sc_data_config *);
const char *sc_radio_get(struct sc_api *, struct sc_radio *);
const char *sc_radio_on(struct sc_api *, struct sc_radio *);
const char *sc_disconnect(struct sc_api *, uint8_t);
const char *sc_connect(struct sc_api *, const struct sc_connection_profile *, struct sc_session_result *);
#endif
