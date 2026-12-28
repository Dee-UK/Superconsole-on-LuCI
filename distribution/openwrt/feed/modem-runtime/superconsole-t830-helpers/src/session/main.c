#include "session.h"
#include <dlfcn.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int output_fd = -1;
static void deadline(int ignored) {
  (void)ignored;
  static const char message[] = "{\"schema\":1,\"state\":\"unavailable\",\"error\":\"process_deadline\",\"session\":null}\n";
  if (output_fd >= 0) (void)write(output_fd, message, sizeof(message)-1);
  _exit(124);
}
static bool cid_value(const char *s, uint8_t *n) {
  if (!s || strlen(s) != 1 || *s < '0' || *s > '7') return false;
  *n = *s - '0'; return true;
}
static bool generation_value(const char *s) {
  return s && strlen(s) >= 40 && strlen(s) < 100 &&
    strspn(s, "0123456789abcdef:-") == strlen(s);
}
/* Versioned stdin contract. Secrets never enter argv or JSON output. */
static bool input_line(char *out, size_t size) {
  size_t used = 0;
  int c;
  while ((c = fgetc(stdin)) != EOF && c != '\n') {
    if (used + 1 >= size || c < 32 || c == 127) return false;
    out[used++] = (char)c;
  }
  out[used] = 0;
  return c == '\n';
}
static bool enum_line(uint8_t *out, unsigned min, unsigned max) {
  char value[3];
  if (!input_line(value, sizeof(value)) || strlen(value) != 1 ||
      (unsigned char)value[0] < '0' + min || (unsigned char)value[0] > '0' + max) return false;
  *out = (uint8_t)(value[0] - '0'); return true;
}
static bool input_profile(struct sc_connection_profile *p) {
  p->pdp = p->roaming = MIPC_APN_PDP_TYPE_IPV4;
  p->auth = MIPC_APN_AUTH_TYPE_NONE;
  if (!input_line(p->apn, sizeof(p->apn)) || !p->apn[0] ||
      strspn(p->apn, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_") != strlen(p->apn)) return false;
  if (feof(stdin)) return false;
  int c = fgetc(stdin);
  if (c == EOF) return !ferror(stdin); /* Existing IPv4/no-auth caller. */
  if (ungetc(c, stdin) == EOF) return false;
  char version[32];
  if (!input_line(version, sizeof(version))) return false;
  if (!strcmp(version, "auth=chap-empty")) p->auth = MIPC_APN_AUTH_TYPE_CHAP;
  else if (!strcmp(version, "profile-v2")) {
    if (!enum_line(&p->pdp, 1, 3) || !enum_line(&p->roaming, 1, 3) ||
        !enum_line(&p->auth, 0, 3) ||
        !input_line(p->username, sizeof(p->username)) ||
        !input_line(p->password, sizeof(p->password))) return false;
    if (!p->auth && (p->username[0] || p->password[0])) return false;
  } else return false;
  return fgetc(stdin) == EOF && !ferror(stdin);
}
int main(int argc, char **argv) {
  if (argc == 2 && !strcmp(argv[1], "--describe")) {
    puts("{\"schema\":1,\"operations\":[\"radio\",\"radio-on\",\"data-config\",\"diagnostic\",\"connect\",\"query\",\"disconnect\"],\"connect_profile\":\"IPv4/IPv6/IPv4v6; no-auth/PAP/CHAP/auto; bounded stdin credentials\",\"host_network_owner\":\"OpenWrt\"}");
    return 0;
  }
  const char *library = NULL, *operation = NULL, *generation = NULL;
  uint8_t cid = 255;
  for (int i = 1; i < argc; i += 2) {
    if (i + 1 >= argc) return 2;
    if (!strcmp(argv[i], "--library") && !library) library = argv[i+1];
    else if (!strcmp(argv[i], "--operation") && !operation) operation = argv[i+1];
    else if (!strcmp(argv[i], "--generation") && !generation) generation = argv[i+1];
    else if (!strcmp(argv[i], "--cid") && cid == 255) {
      if (!cid_value(argv[i+1], &cid)) return 2;
    } else return 2;
  }
  if (!library || library[0] != '/' || !operation || !generation_value(generation)) return 2;
  bool query = !strcmp(operation, "query"), disconnect = !strcmp(operation, "disconnect"),
    radio = !strcmp(operation, "radio"), on = !strcmp(operation, "radio-on"),
    connect = !strcmp(operation, "connect"), config = !strcmp(operation, "data-config"),
    diagnostic = !strcmp(operation, "diagnostic");
  if (!(query || disconnect || radio || on || connect || config || diagnostic) ||
      ((query || disconnect) != (cid != 255))) return 2;
  struct sc_connection_profile profile = {0};
  if (connect && !input_profile(&profile)) return 2;
  output_fd = dup(STDOUT_FILENO);
  FILE *out = output_fd >= 0 ? fdopen(output_fd, "w") : NULL;
  if (!out || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) return 1;
  struct sigaction action = {0}; action.sa_handler = deadline;
  sigemptyset(&action.sa_mask);
  if (sigaction(SIGALRM, &action, NULL)) return 1;
  alarm(65); /* Includes library init, operations and close; no retry loop. */
  struct sc_api api = {0};
  const char *error = NULL;
  void *handle = dlopen(library, RTLD_NOW | RTLD_LOCAL);
  bool initialized = false;
  struct sc_session_result state = {0};
  if (!handle) { error = "library_load"; goto emit; }
#define SC_LOAD(name) do { \
    void *symbol = dlsym(handle, #name); \
    if (!symbol) { error = "library_api"; goto emit; } \
    _Static_assert(sizeof(api.name) == sizeof(symbol), "function pointer size"); \
    memcpy(&api.name, &symbol, sizeof(symbol)); \
  } while (0);
  SC_MIPC_FUNCTIONS(SC_LOAD)
#undef SC_LOAD
  if (api.mipc_init("mipc_wan_cli") != 0) { error = "transport_init"; goto emit; }
  initialized = true;
  if (radio) error = sc_radio_get(&api, &state.radio);
  else if (on) error = sc_radio_on(&api, &state.radio);
  else if (connect) error = sc_connect(&api, &profile, &state);
  else if (config) error = sc_data_config_get(&api, &state.data_before);
  else if (diagnostic) sc_diagnostics_get(&api, &state.diagnostic);
  else if (query) error = sc_observe(&api, cid, 5000, &state.facts);
  else error = sc_disconnect(&api, cid);
  if (radio || query) sc_diagnostics_get(&api, &state.diagnostic);
emit:
  /* Close before publishing success, so a stuck close cannot leave valid facts. */
  if (initialized) api.mipc_deinit();
  alarm(0);
  fprintf(out, "{\"schema\":1,\"generation\":\"%s\",\"operation\":\"%s\",\"state\":\"%s\",\"error\":", generation, operation, error ? "unavailable" : "reported");
  if (error) fprintf(out, "\"%s\"", error); else fputs("null", out);
  fprintf(out, ",\"activation_confirmed\":%s,\"cleanup_attempted\":%s,\"cleanup_confirmed\":%s,\"radio\":", state.activated ? "true" : "false", state.cleanup_attempted ? "true" : "false", state.cleanup_confirmed ? "true" : "false");
  if (!error && (radio || on || connect)) fprintf(out, "{\"software_on\":%s,\"hardware_on\":%s}", state.radio.software ? "true" : "false", state.radio.hardware ? "true" : "false");
  else fputs("null", out);
  fprintf(out, ",\"mobile_data_enabled_verified\":%s,\"data_allow_acknowledged\":%s,\"data_before\":[", state.data_config_enabled ? "true" : "false", state.data_allow_acknowledged ? "true" : "false");
  for (unsigned i = 0; i < 6; i++) {
    if (i) fputc(',', out);
    if (state.data_before.present[i]) fprintf(out, "%u", state.data_before.value[i]); else fputs("null", out);
  }
  fputs("],\"data_after\":[", out);
  for (unsigned i = 0; i < 6; i++) {
    if (i) fputc(',', out);
    if (state.data_after.present[i]) fprintf(out, "%u", state.data_after.value[i]); else fputs("null", out);
  }
  fputs("],\"activation_result\":", out);
  if (state.has_activation_result) fprintf(out, "%u", state.activation_result); else fputs("null", out);
  fputs(",\"requested_auth_type\":", out);
  if (connect) fprintf(out, "%u", profile.auth); else fputs("null", out);
  fputs(",\"requested_pdp_type\":", out);
  if (connect) fprintf(out, "%u", profile.pdp); else fputs("null", out);
  fputs(",\"requested_roaming_type\":", out);
  if (connect) fprintf(out, "%u", profile.roaming); else fputs("null", out);
  fputs(",\"requested_bearer_bitmask\":", out);
  if (connect) fprintf(out, "%u", SC_DATA_BEARER_DEFAULT); else fputs("null", out);
  fputs(",\"profile_validation\":", out);
  if (state.profile_observed) fprintf(out,
    "{\"apn_matches\":%s,\"pdp_compatible\":%s,\"ipv4_compatible_pdp\":%s,\"interface_matches\":%s,\"observed_pdp\":%u,\"observed_interface\":%u,\"activated_interface\":%u}",
    state.profile_apn_matches ? "true" : "false", state.profile_pdp_matches ? "true" : "false",
    (state.profile_pdp_matches && state.facts.v4.count) ? "true" : "false",
    state.profile_interface_matches ? "true" : "false", state.observed_pdp, state.observed_interface, state.activated_interface);
  else fputs("null", out);
  fputs(",\"diagnostic\":", out); sc_diagnostics_emit(out, &state.diagnostic);
  fputs(",\"session\":", out);
  if (!error && (query || connect)) sc_emit(out, 1, query ? cid : state.facts.cid, NULL, &state.facts);
  else fputs("null", out);
  fputs("}\n", out); fclose(out);
  return error ? 1 : 0;
}
