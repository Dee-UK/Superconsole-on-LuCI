#ifndef CONTROLLED_LIFECYCLE_H
#define CONTROLLED_LIFECYCLE_H
#include <stdint.h>
enum phase { OBSERVING, SCANNING, STOPPING, STOPPED, RECOVERY_REQUIRED };
struct lifecycle {
    enum phase phase;
    uint64_t deadline;
    int used, scan_seen, stop_seen;
    uint32_t scan_result, stop_result;
};
void lc_init(struct lifecycle *s);
int lc_start(struct lifecycle *s, uint64_t now, unsigned seconds);
int lc_stop(struct lifecycle *s, uint64_t now);
int lc_due(struct lifecycle *s, uint64_t now);
void lc_reply(struct lifecycle *s, int stop, uint32_t result);
#endif
