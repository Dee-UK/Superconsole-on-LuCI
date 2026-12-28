# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk
include $(INCLUDE_DIR)/image.mk
include $(TOPDIR)/target/linux/superconsole-common/board-images.mk
# Relative: OpenWrt lists the devices before BOARD is known.
include ./board.mk

$(eval $(call BuildImage))
