# SPDX-License-Identifier: GPL-2.0-only
# SuperConsole common distribution: MediaTek MT6990 (T830) family target (ADR-0015).
# Staged into the pinned OpenWrt tree as target/linux/mt6990. The kernel is not built
# here: the common prebuilt-kernel stage consumes one admitted SC-KERNEL cohort
# (SC_KERNEL_COHORT). SoC differences are this file, board differences the image
# recipes and devices/<id>; the stage itself is shared with mt6890.
include $(TOPDIR)/rules.mk

ARCH:=aarch64
BOARD:=mt6990
BOARDNAME:=MediaTek MT6990 (SuperConsole)
FEATURES:=fpu emmc ext4 squashfs usb
KERNELNAME:=Image
SUBTARGETS:=generic
KERNEL_PATCHVER:=6.18

include $(INCLUDE_DIR)/target.mk

define Target/Description
	MediaTek MT6990 cellular routers. Packages are aarch64_generic (ADR-0007);
	the kernel and modules come from one verified SC-KERNEL cohort.
endef

include $(TOPDIR)/target/linux/superconsole-common/prebuilt-kernel.mk

$(eval $(call BuildTarget))
