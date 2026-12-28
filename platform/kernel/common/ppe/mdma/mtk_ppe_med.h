/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_MED_H
#define _SC_MTK_PPE_MED_H
#include <linux/notifier.h>
#include <linux/types.h>

/* Internal MED host-info owner v1. The MED driver owns its existing mapping,
 * reservation and ring. Only its DPMAIF receive path consumes once per delivered
 * frame or drop. Hints are observations, never flowtable/bind authority. A raw
 * entry can be a hardware miss sentinel; never index a FOE table from a hint.
 */
enum mtk_ppe_med_event {
 MTK_PPE_MED_STOP = 0,
 MTK_PPE_MED_READY,
 MTK_PPE_MED_FAULT,
};
struct mtk_ppe_med_hint {
 u64 generation;
 u16 entry, buffer_id;
 u8 reason, host, last, pit_count, pit_index_low, host_count;
};
struct mtk_ppe_med_status {
 u64 generation, consumed, dropped, unavailable, bad_index, timeouts;
 bool ready, faulted;
};
struct net_device;
struct mtk_ppe_mdma_endpoint;
/* Caller holds a live netdev reference and RCU. Authenticates actual private/controller membership,
 * MED readiness and an IP-mode endpoint; output metadata alone is not a lease.
 */
int mtk_ppe_ccmni_endpoint(const struct net_device *dev,
                           struct mtk_ppe_mdma_endpoint *endpoint);
bool mtk_ppe_med_ready(void);
void mtk_ppe_med_status(struct mtk_ppe_med_status *status);
/* NAPI/atomic safe; bounded polling, no allocation/reset/duplicate mapping.
 * On any failure the output is cleared. A failed ACK is never retried: the
 * owner latches a permanent fault and schedules process-context revocation.
 */
int mtk_ppe_med_consume(bool drop, struct mtk_ppe_med_hint *hint);
/* Process context only. The callback must revoke hardware before transport
 * ownership is withdrawn. Do not hold frontend/flow locks while registering or
 * unregistering, or recursively alter this notifier chain from its callback.
 */
int mtk_ppe_med_register_notifier(struct notifier_block *notifier);
int mtk_ppe_med_unregister_notifier(struct notifier_block *notifier);
#endif
