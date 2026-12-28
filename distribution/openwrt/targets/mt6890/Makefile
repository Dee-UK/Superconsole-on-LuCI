# SPDX-License-Identifier: GPL-2.0-only
# SuperConsole common distribution: MediaTek MT6890 (T750) family target (ADR-0015).
# Staged into the pinned OpenWrt tree as target/linux/mt6890. The kernel is not built
# here: the common prebuilt-kernel stage consumes one admitted SC-KERNEL cohort
# (SC_KERNEL_COHORT). SoC differences are this file, board differences the image
# recipes and devices/<id>; the stage itself is shared with mt6990.
include $(TOPDIR)/rules.mk

ARCH:=aarch64
BOARD:=mt6890
BOARDNAME:=MediaTek MT6890 (SuperConsole)
FEATURES:=fpu nand emmc ext4 squashfs usb pci pcie
KERNELNAME:=Image
SUBTARGETS:=generic
KERNEL_PATCHVER:=6.12
# Distribution composition supplies the kernel series for a 6.18 cohort.
-include $(TOPDIR)/target/linux/$(BOARD)/kernel-series.mk

include $(INCLUDE_DIR)/target.mk

define Target/Description
	MediaTek MT6890 cellular routers. Packages are aarch64_generic (ADR-0007);
	the kernel and modules come from one verified SC-KERNEL cohort.
endef

include $(TOPDIR)/target/linux/superconsole-common/prebuilt-kernel.mk

$(eval $(call BuildTarget))
