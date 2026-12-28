/* SPDX-License-Identifier: GPL-2.0-only */
/* Included in the native MED owner after its private initialization state.
 * The ring is not remapped or exported to the PPE core or Ethernet adapter.
 */
#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_MED)
#include <linux/iopoll.h>
#include <linux/mtk_ppe_med.h>
#include <linux/spinlock.h>
#include <linux/unaligned.h>
#include <linux/workqueue.h>

/* The owner maps the complete MEDHW aperture. SSR1's host-info ring is
 * 0x28000 bytes into it, not at the mapping's control-register base.
 * Reuse that mapping; the pinned native/legacy declarations agree on both SoCs.
 */
#define SC_MED_HOST_RING_OFFSET 0x28000
#define SC_MED_HOST_WRITE_INDEX (SC_MED_HOST_RING_OFFSET + 0x90)
#define SC_MED_HOST_READ_INDEX (SC_MED_HOST_RING_OFFSET + 0x94)
#define SC_MED_HOST_DECREMENT (SC_MED_HOST_RING_OFFSET + 0xb4)
#define SC_MED_HOST_INDEX_MASK GENMASK(17, 0)
#define SC_MED_HOST_ENTRY_BYTES 8
#define SC_MED_HOST_POLL_US 100

static DEFINE_SPINLOCK(native_med_ring_lock);
static DEFINE_MUTEX(native_med_notify_lock);
static BLOCKING_NOTIFIER_HEAD(native_med_notifiers);
static struct mtk_ppe_med_status native_med_state = { .generation = 1 };
static bool native_med_initialized;

static bool native_med_descriptor_valid(void)
{
 const struct medmcu_desc_info_t *desc = &g_medmcu.desc[HNAT_INFO_HOST];
 return READ_ONCE(driver_init_done) && g_medmcu.medhw_base &&
        desc->base_virt && desc->sz && !(desc->sz % SC_MED_HOST_ENTRY_BYTES) &&
        desc->sz / SC_MED_HOST_ENTRY_BYTES <= (u64)SC_MED_HOST_INDEX_MASK + 1 &&
        !(desc->phy_base & (SC_MED_HOST_ENTRY_BYTES - 1)) &&
        !((unsigned long)desc->base_virt & (SC_MED_HOST_ENTRY_BYTES - 1)) &&
        desc->phy_base && desc->phy_base <= U64_MAX - desc->sz &&
        desc->phy_base == scp_reserve_mblock[SCP_A_HNAT_INFO_HOST_MEM_ID].start_phys &&
        (unsigned long)desc->base_virt == scp_reserve_mblock[SCP_A_HNAT_INFO_HOST_MEM_ID].start_virt &&
        desc->sz == scp_reserve_mblock[SCP_A_HNAT_INFO_HOST_MEM_ID].size;
}

static void native_med_advance_generation(void)
{
 if (native_med_state.generation == U64_MAX) {
  native_med_state.ready = false;
  native_med_state.faulted = true;
 } else {
  native_med_state.generation++;
 }
}

static void native_med_fault_notify(struct work_struct *work)
{
 (void)work;
 mutex_lock(&native_med_notify_lock);
 blocking_notifier_call_chain(&native_med_notifiers, MTK_PPE_MED_FAULT, NULL);
 mutex_unlock(&native_med_notify_lock);
}
static DECLARE_WORK(native_med_fault_work, native_med_fault_notify);

bool mtk_ppe_med_ready(void)
{
 unsigned long flags;
 bool ready;
 spin_lock_irqsave(&native_med_ring_lock, flags);
 ready = native_med_initialized && native_med_state.ready && !native_med_state.faulted;
 spin_unlock_irqrestore(&native_med_ring_lock, flags);
 return ready;
}
EXPORT_SYMBOL_GPL(mtk_ppe_med_ready);

/* The host-info slot belongs to the MED downlink path, not to the PPE consumer:
 * the vendor receive path returns one slot for every delivered or dropped packet.
 * When the owner cannot read a hint (not ready, stopped or faulted), still return
 * the slot, or MED stops producing downlink once the ring fills (observed on
 * ER701/MT6990 as a permanent stall after a fixed packet count). Only a present
 * entry is returned, so an empty ring is never decremented. No hint is produced.
 */
static void native_med_return_slot_locked(void __iomem *base)
{
 u32 value, read_index;
 if (!base || !READ_ONCE(driver_init_done))
  return;
 if (readl_poll_timeout_atomic(base + SC_MED_HOST_DECREMENT, value,
                               !(value & BIT(31)), 1, SC_MED_HOST_POLL_US))
  return;
 read_index = readl(base + SC_MED_HOST_READ_INDEX) & SC_MED_HOST_INDEX_MASK;
 if (readl_poll_timeout_atomic(base + SC_MED_HOST_WRITE_INDEX, value,
          (value & SC_MED_HOST_INDEX_MASK) != read_index, 1, SC_MED_HOST_POLL_US))
  return;
 writel(BIT(31) | 1, base + SC_MED_HOST_DECREMENT);
 (void)readl_poll_timeout_atomic(base + SC_MED_HOST_DECREMENT, value,
                                 !(value & BIT(31)), 1, SC_MED_HOST_POLL_US);
}

void mtk_ppe_med_status(struct mtk_ppe_med_status *status)
{
 unsigned long flags;
 if (!status)
  return;
 spin_lock_irqsave(&native_med_ring_lock, flags);
 *status = native_med_state;
 spin_unlock_irqrestore(&native_med_ring_lock, flags);
}
EXPORT_SYMBOL_GPL(mtk_ppe_med_status);

int mtk_ppe_med_consume(bool drop, struct mtk_ppe_med_hint *hint)
{
 struct mtk_ppe_med_hint observed = {};
 const struct medmcu_desc_info_t *desc = &g_medmcu.desc[HNAT_INFO_HOST];
 void __iomem *base = g_medmcu.medhw_base;
 unsigned long flags;
 u32 read_index, write_index, value, first, second;
 u8 snapshot[SC_MED_HOST_ENTRY_BYTES];
 bool fault = false;
 int ret = -ENODEV;
 if (!hint)
  return -EINVAL;
 memset(hint, 0, sizeof(*hint));
 spin_lock_irqsave(&native_med_ring_lock, flags);
 if (!native_med_initialized || !native_med_state.ready || native_med_state.faulted) {
  native_med_state.unavailable++;
  if (native_med_initialized)
   native_med_return_slot_locked(base);
  goto out;
 }
 if (!native_med_descriptor_valid()) {
  ret = -EINVAL;
  fault = true;
  goto out;
 }
 /* A previous acknowledgement must have completed before using its index. */
 ret = readl_poll_timeout_atomic(base + SC_MED_HOST_DECREMENT, value,
                                !(value & BIT(31)), 1, SC_MED_HOST_POLL_US);
 if (ret) {
  native_med_state.timeouts++;
  fault = true;
  goto out;
 }
 read_index = readl(base + SC_MED_HOST_READ_INDEX) & SC_MED_HOST_INDEX_MASK;
 ret = readl_poll_timeout_atomic(base + SC_MED_HOST_WRITE_INDEX, value,
          (value & SC_MED_HOST_INDEX_MASK) != read_index, 1, SC_MED_HOST_POLL_US);
 if (ret) {
  native_med_state.timeouts++;
  fault = true;
  goto out;
 }
 write_index = value & SC_MED_HOST_INDEX_MASK;
 if (read_index >= desc->sz / SC_MED_HOST_ENTRY_BYTES ||
     write_index >= desc->sz / SC_MED_HOST_ENTRY_BYTES) {
  native_med_state.bad_index++;
  ret = -ERANGE;
  fault = true;
  goto out;
 }
 /* Order the producer index before the owner's existing reserved-memory read. */
 rmb();
 memcpy_fromio(snapshot, desc->base_virt + read_index * SC_MED_HOST_ENTRY_BYTES,
               sizeof(snapshot));
 first = get_unaligned_le32(snapshot);
 second = get_unaligned_le32(snapshot + 4);
 observed = (struct mtk_ppe_med_hint) {
  .generation = native_med_state.generation,
  .entry = first & GENMASK(14, 0), .host = (first >> 15) & 1,
  .reason = (first >> 16) & 31, .last = (first >> 21) & 1,
  .pit_count = (first >> 22) & 31, .pit_index_low = (first >> 27) & 31,
  .host_count = second & 63, .buffer_id = second >> 16,
 };
 /* Do not return the slot before every snapshot read has completed. */
 mb();
 writel(BIT(31) | 1, base + SC_MED_HOST_DECREMENT);
 ret = readl_poll_timeout_atomic(base + SC_MED_HOST_DECREMENT, value,
                                !(value & BIT(31)), 1, SC_MED_HOST_POLL_US);
 if (ret) {
  native_med_state.timeouts++;
  fault = true;
  goto out;
 }
 native_med_state.consumed++;
 if (drop)
  native_med_state.dropped++;
 else
  *hint = observed;
out:
 if (fault) {
  native_med_state.ready = false;
  native_med_state.faulted = true;
  native_med_advance_generation();
 }
 spin_unlock_irqrestore(&native_med_ring_lock, flags);
 if (fault)
  schedule_work(&native_med_fault_work);
 return ret;
}
EXPORT_SYMBOL_GPL(mtk_ppe_med_consume);

int mtk_ppe_med_register_notifier(struct notifier_block *notifier)
{
 int ret;
 struct mtk_ppe_med_status status;
 if (!notifier || !notifier->notifier_call)
  return -EINVAL;
 mutex_lock(&native_med_notify_lock);
 ret = blocking_notifier_chain_register(&native_med_notifiers, notifier);
 if (!ret) {
  mtk_ppe_med_status(&status);
  notifier->notifier_call(notifier, status.faulted ? MTK_PPE_MED_FAULT :
                          status.ready ? MTK_PPE_MED_READY : MTK_PPE_MED_STOP, NULL);
 }
 mutex_unlock(&native_med_notify_lock);
 return ret;
}
EXPORT_SYMBOL_GPL(mtk_ppe_med_register_notifier);

int mtk_ppe_med_unregister_notifier(struct notifier_block *notifier)
{
 int ret;
 mutex_lock(&native_med_notify_lock);
 ret = blocking_notifier_chain_unregister(&native_med_notifiers, notifier);
 mutex_unlock(&native_med_notify_lock);
 return ret;
}
EXPORT_SYMBOL_GPL(mtk_ppe_med_unregister_notifier);

static int native_med_scp_event(struct notifier_block *notifier,
                                 unsigned long event, void *data)
{
 unsigned long flags, notify;
 (void)notifier;
 (void)data;
 if (event != SCP_EVENT_READY && event != SCP_EVENT_STOP &&
     event != SCP_EVENT_STOP_ACK && event != SCP_EVENT_STOP_BY_WDT)
  return NOTIFY_DONE;
 mutex_lock(&native_med_notify_lock);
 spin_lock_irqsave(&native_med_ring_lock, flags);
 native_med_advance_generation();
 native_med_state.ready = event == SCP_EVENT_READY &&
                         !native_med_state.faulted && native_med_descriptor_valid();
 notify = native_med_state.faulted ? MTK_PPE_MED_FAULT :
          native_med_state.ready ? MTK_PPE_MED_READY : MTK_PPE_MED_STOP;
 spin_unlock_irqrestore(&native_med_ring_lock, flags);
 blocking_notifier_call_chain(&native_med_notifiers, notify, NULL);
 mutex_unlock(&native_med_notify_lock);
 return NOTIFY_OK;
}

static struct notifier_block native_med_scp_notifier = {
 .notifier_call = native_med_scp_event,
 .priority = 100,
};

static void native_med_owner_init(void)
{
 unsigned long flags;
 spin_lock_irqsave(&native_med_ring_lock, flags);
 native_med_initialized = true;
 spin_unlock_irqrestore(&native_med_ring_lock, flags);
 scp_A_register_notify(&native_med_scp_notifier);
}
#endif
