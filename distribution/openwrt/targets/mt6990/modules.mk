# MT6990 family kernel packages: the cohort's modules only (ADR-0015).
#
# The SPMI controller and the MT6361 PMIC provide the MSDC1 SDIO I/O rail (LDO28 "vmc",
# vqmmc-supply of /mmc@11240000). In the ER701 kernel cohorts these are modules, so
# MSDC1 defers until they load. They must therefore load early and unconditionally from
# the kernel package's own autoload entry, not from a board startup service gated on the
# modem (the heritage S98 er701-start-native-wifi loaded them only after md1:4, which put
# SDIO card detection at about 40 s; qualification/kernel/ER701-STARTUP-RECOVERY.md).
#
# Module names, flat-module observation (heritage kernel 6.18.44-er701-openwrt3, read-only,
# 4 Dec 2026): spmi, spmi-mt6990, mt6361, mt6361-regulator; spmi is used by spmi_mt6990
# and mt6361; spmi-devres is present but not loaded. LINUX_DIR paths and KCONFIG symbols
# are for the integrated cohort and are checked against its modules.order by the image
# manifest (a wrong path fails the package build, it cannot select another module).
SC_INTREE_WIRELESS_TARGET:=TARGET_mt6990

define KernelPackage/intree-spmi-mt6990
  SUBMENU:=Other modules (kernel cohort)
  TITLE:=SPMI core and MT6990 PMIF/SPMI controller from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET)
  KCONFIG:=CONFIG_SPMI CONFIG_SPMI_MT6990
  FILES:= \
	$(LINUX_DIR)/drivers/spmi/spmi.ko \
	$(LINUX_DIR)/drivers/spmi/spmi-mt6990.ko
  AUTOLOAD:=$(call AutoProbe,spmi spmi-mt6990,1)
endef
$(eval $(call KernelPackage,intree-spmi-mt6990))

define KernelPackage/intree-mt6361
  SUBMENU:=Other modules (kernel cohort)
  TITLE:=MT6361 PMIC core and regulators from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-spmi-mt6990
  KCONFIG:=CONFIG_MFD_MT6361 CONFIG_REGULATOR_MT6361
  FILES:= \
	$(LINUX_DIR)/drivers/mfd/mt6361.ko \
	$(LINUX_DIR)/drivers/regulator/mt6361-regulator.ko
  AUTOLOAD:=$(call AutoProbe,mt6361 mt6361-regulator,2)
endef
$(eval $(call KernelPackage,intree-mt6361))

# Common in-kernel cfg80211 stack and native GPIO buttons (shared with mt6890).
include $(TOPDIR)/target/linux/superconsole-common/modules-intree-wireless.mk
include $(TOPDIR)/target/linux/superconsole-common/modules-intree-input.mk

# RTL8189ES SDIO Wi-Fi (MSDC1, function 1): the cohort's native in-tree driver, module 8189es
# (observed name on the heritage unit; source prefix drivers/net/wireless/realtek/rtl8189es
# in integrated-source.lock.json). It needs the vmc rail, hence the MT6361 dependency and the
# later autoload order. The per-unit RAM calibration named by the board DT
# (realtek,calibration-firmware) must be served before probe; that provider is a separate
# packet (RF encode verification), and until it exists the driver refuses rather than
# falling back to a generic profile.
define KernelPackage/intree-rtl8189es
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=Realtek RTL8189ES SDIO Wi-Fi from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-cfg80211 +kmod-intree-mt6361
  KCONFIG:=CONFIG_RTL8189ES
  FILES:=$(LINUX_DIR)/drivers/net/wireless/realtek/rtl8189es/8189es.ko
  AUTOLOAD:=$(call AutoProbe,8189es)
endef
$(eval $(call KernelPackage,intree-rtl8189es))
