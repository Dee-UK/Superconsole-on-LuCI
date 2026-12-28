/* Link-time stub for the Y5's /usr/lib/libmipc_msg.so (which has no SONAME).
 * Only provides symbols + SONAME; the real library is loaded on the modem. */
void mipc_init(void) {}
void mipc_deinit(void) {}
void mipc_msg_init(void) {}
void mipc_msg_add_tlv(void) {}
void mipc_msg_sync_timeout(void) {}
void mipc_msg_get_val_ptr(void) {}
void mipc_msg_get_tlv_num(void) {}
void mipc_msg_deinit(void) {}
void mipc_msg_set_timeout_once(void) {}
