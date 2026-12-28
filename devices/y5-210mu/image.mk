# SPDX-License-Identifier: GPL-2.0-only
define Device/greenpacket_y5-210mu
  DEVICE_VENDOR := GreenPacket
  DEVICE_MODEL := Y5-210MU
  SOC := mt6890
  BLOCKSIZE := 64k
  $(Device/sc-containers)
endef
TARGET_DEVICES += greenpacket_y5-210mu
