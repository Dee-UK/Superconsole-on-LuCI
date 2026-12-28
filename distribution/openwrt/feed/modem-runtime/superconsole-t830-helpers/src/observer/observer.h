#ifndef SC_ER701_OBSERVER_H
#define SC_ER701_OBSERVER_H
#include "mipc_msg_host.h"
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

/* Vendor headers stay external. All implementation here is SuperConsole-owned.
 * Only transport open/close and DATA_GET_CALL are exposed; no router policy
 * API. */
#define SC_MIPC_FUNCTIONS(X)                                                   \
  X(mipc_init)                                                                 \
  X(mipc_deinit) X(mipc_msg_init) X(mipc_msg_deinit) X(mipc_msg_add_tlv)       \
      X(mipc_msg_get_val_ptr) X(mipc_msg_sync_timeout)                         \
          X(mipc_msg_set_timeout_once)
struct sc_api {
  bool trace_widths;
#define SC_SLOT(name) __typeof__(&name) name;
  SC_MIPC_FUNCTIONS(SC_SLOT)
#undef SC_SLOT
};
struct sc_addresses {
  unsigned count;
  unsigned width;
  uint8_t values[4][16];
};
struct sc_facts {
  uint8_t cid, pdp;
  bool has_apn;
  char apn[MIPC_MAX_APN_LEN + 1];
  uint32_t interface_id, mtu4, mtu6;
  bool has_mtu4, has_mtu6, has_gateway4, has_gateway6;
  uint8_t gateway4[4], gateway6[16];
  struct sc_addresses v4, v6, dns4, dns6;
};
/* Error returns never retain facts from a previous or partially decoded reply.
 */
const char *sc_observe(struct sc_api *, uint8_t, unsigned, struct sc_facts *);
void sc_emit(FILE *, unsigned, uint8_t, const char *, const struct sc_facts *);
#endif
