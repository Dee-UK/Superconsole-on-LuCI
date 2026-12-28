# SPDX-License-Identifier: GPL-2.0-only
define Device/tplink_er701
  DEVICE_VENDOR := TP-Link
  DEVICE_MODEL := ER701
  SOC := mt6990
  BLOCKSIZE := 64k
  $(Device/sc-containers)
endef
TARGET_DEVICES += tplink_er701
