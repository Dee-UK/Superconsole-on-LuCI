#include "observer.h"
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifndef SC_API_REFERENCE
#define SC_API_REFERENCE "unbound-development"
#endif
static int output_fd = -1;
static void deadline(int ignored) {
  (void)ignored;
  static const char message[] =
      "{\"schema\":1,\"hardware_qualified\":false,\"state\":\"unavailable\","
      "\"error\":\"process_deadline\",\"facts\":null}\n";
  if (output_fd >= 0)
    (void)write(output_fd, message, sizeof(message) - 1);
  _exit(124);
}
static bool number(const char *s, unsigned low, unsigned high, unsigned *out) {
  if (!s || !*s || strspn(s, "0123456789") != strlen(s))
    return false;
  errno = 0;
  char *end = NULL;
  unsigned long n = strtoul(s, &end, 10);
  if (errno || *end || n < low || n > high)
    return false;
  *out = (unsigned)n;
  return true;
}
int main(int argc, char **argv) {
  if (argc == 2 && !strcmp(argv[1], "--describe")) {
    printf("{\"schema\":1,\"api_reference\":\"%s\",\"operation\":\"DATA_GET_"
           "CALL\",\"writes_enabled\":false,\"hardware_qualified\":false}\n",
           SC_API_REFERENCE);
    return 0;
  }
  const char *library = NULL;
  bool trace_widths = false;
  unsigned cid = UINT_MAX, samples = 1, timeout = 3000;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--trace-widths")) {
      trace_widths = true;
      continue;
    }
    if (i + 1 >= argc) {
      fputs("option value required\n", stderr);
      return 2;
    }
    if (!strcmp(argv[i], "--library")) {
      library = argv[++i];
      continue;
    }
    if (!strcmp(argv[i], "--cid")) {
      if (!number(argv[++i], 0, 7, &cid))
        return 2;
      continue;
    }
    if (!strcmp(argv[i], "--samples")) {
      if (!number(argv[++i], 1, 8, &samples))
        return 2;
      continue;
    }
    if (!strcmp(argv[i], "--timeout-ms")) {
      if (!number(argv[++i], 100, 10000, &timeout))
        return 2;
      continue;
    }
    fputs("unsupported option; this observer has no setters\n", stderr);
    return 2;
  }
  if (!library || library[0] != '/' || cid == UINT_MAX) {
    fputs("Use --describe, or --library /absolute/libmipc_msg.so --cid 0..7 "
          "[--samples 1..8] [--timeout-ms 100..10000]\n",
          stderr);
    return 2;
  }
  /* Keep vendor library chatter off the structured facts stream. */
  output_fd = dup(STDOUT_FILENO);
  if (output_fd < 0)
    return 1;
  FILE *out = fdopen(output_fd, "w");
  if (!out)
    return 1;
  if (dup2(STDERR_FILENO, STDOUT_FILENO) < 0)
    return 1;
  struct sigaction action = {0};
  action.sa_handler = deadline;
  sigemptyset(&action.sa_mask);
  if (sigaction(SIGALRM, &action, NULL))
    return 1;
  unsigned seconds = (timeout + 999) / 1000 + 1;
  alarm(seconds);
  void *handle = dlopen(library, RTLD_NOW | RTLD_LOCAL);
  if (!handle) {
    sc_emit(out, 0, cid, "library_load", NULL);
    return 1;
  }
  struct sc_api api = {0};
  api.trace_widths = trace_widths;
#define SC_LOAD(name)                                                          \
  do {                                                                         \
    void *symbol = dlsym(handle, #name);                                       \
    if (!symbol) {                                                             \
      sc_emit(out, 0, cid, "library_api", NULL);                               \
      return 1;                                                                \
    }                                                                          \
    _Static_assert(sizeof(api.name) == sizeof(symbol),                         \
                   "function pointer size");                                   \
    memcpy(&api.name, &symbol, sizeof(symbol));                                \
  } while (0);
  SC_MIPC_FUNCTIONS(SC_LOAD)
#undef SC_LOAD
  /* Transport client name is an SDK port selector, not the old CLI program. */
  if (api.mipc_init("mipc_wan_cli") != 0) {
    sc_emit(out, 0, cid, "transport_init", NULL);
    return 1;
  }
  alarm(0);
  bool failed = false;
  for (unsigned sequence = 1; sequence <= samples; sequence++) {
    alarm(seconds);
    struct sc_facts facts;
    const char *error = sc_observe(&api, cid, timeout, &facts);
    alarm(0);
    sc_emit(out, sequence, cid, error, &facts);
    if (error)
      failed = true;
  }
  alarm(seconds);
  api.mipc_deinit();
  alarm(0);
  /* Process exit releases the loaded library; no vendor background service. */
  fclose(out);
  return failed ? 1 : 0;
}
