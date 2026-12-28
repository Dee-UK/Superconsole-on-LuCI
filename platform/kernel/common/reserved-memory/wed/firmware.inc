/* SPDX-License-Identifier: GPL-2.0-only */
/* Validate offsets before forming any pointer into a firmware image. */
static int sc_wed_fw_layout(const struct firmware *fw, size_t *payload,
                            unsigned int *count)
{
 const struct mtk_wed_fw_trailer *trailer;
 size_t bytes;
 unsigned int regions;
 if (!fw || !fw->data || fw->size < sizeof(*trailer))
  return -EINVAL;
 bytes = fw->size - sizeof(*trailer);
 regions = fw->data[bytes + offsetof(struct mtk_wed_fw_trailer, num_region)];
 if (!regions || regions > bytes / sizeof(struct mtk_wed_fw_region))
  return -EINVAL;
 *count = regions;
 *payload = bytes - *count * sizeof(struct mtk_wed_fw_region);
 return 0;
}

static int
mtk_wed_mcu_run_firmware(struct mtk_wed_wo *wo, const struct firmware *fw)
{
 size_t payload, offset;
 unsigned int count, index, pass;
 int ret;
 ret = sc_wed_fw_layout(fw, &payload, &count);
 if (ret)
  return ret;
 /* Preflight the entire image before the first MMIO copy or consumed flag.
  * The firmware buffer is immutable; caller ownership/serialization of the
  * existing memory-region table remains the surrounding driver's contract.
  */
 for (pass = 0; pass < 2; pass++) {
  offset = 0;
  for (index = 0; index < count; index++) {
   const struct mtk_wed_fw_region *entry =
       (const void *)(fw->data + payload + index * sizeof(*entry));
   struct mtk_wed_wo_memory_region *region = NULL;
   u32 length = le32_to_cpu(entry->len);
   unsigned int i;
   if (length > payload - offset)
    return -EINVAL;
   for (i = 0; i < ARRAY_SIZE(mem_region); i++) {
    if (mem_region[i].phy_addr != le32_to_cpu(entry->addr) ||
        length > mem_region[i].size)
     continue;
    if (IS_ERR_OR_NULL(mem_region[i].addr))
     return -ENODEV;
    region = &mem_region[i];
    break;
   }
   if (!region)
    return -EINVAL;
   if (pass && (!region->shared || !region->consumed)) {
    memcpy_toio(region->addr, fw->data + offset, length);
    region->consumed = true;
   }
   offset += length;
  }
 }
 return 0;
}
