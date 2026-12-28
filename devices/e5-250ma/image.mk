# SPDX-License-Identifier: GPL-2.0-only
define Device/greenpacket_e5-250ma
  DEVICE_VENDOR := GreenPacket
  DEVICE_MODEL := E5-250MA
  SOC := mt6890
  BLOCKSIZE := 256k
  PAGESIZE := 4096
  $(Device/sc-containers)
endef
TARGET_DEVICES += greenpacket_e5-250ma
