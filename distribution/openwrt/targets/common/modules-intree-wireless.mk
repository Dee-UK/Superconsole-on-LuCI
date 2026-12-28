# KernelPackages for the in-kernel 802.11 stack of an SC-KERNEL cohort (ADR-0015).
# They package the cohort's existing modules from LINUX_DIR and nothing else; KCONFIG
# is only read from the cohort's config (the prebuilt stage never generates a kernel
# config). They are separate from package/kernel/mac80211 and package/kernel/mt76
# (OpenWrt's out-of-tree stack), which are never selected with these (the build
# refuses that combination). A target includes this file from its modules.mk and sets
# SC_INTREE_WIRELESS_TARGET to its target symbol, and SC_INTREE_PCI_HOST_KMOD to the
# package of its PCIe host controller (PCIe Wi-Fi cannot enumerate without one).
WIRELESS_INTREE_MENU:=Wireless Drivers (kernel cohort)

define KernelPackage/intree-cfg80211
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=cfg80211 from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +iw +wifi-scripts +wireless-regdb-signed
  KCONFIG:=CONFIG_CFG80211
  FILES:=$(LINUX_DIR)/net/wireless/cfg80211.ko
  AUTOLOAD:=$(call AutoProbe,cfg80211)
endef
$(eval $(call KernelPackage,intree-cfg80211))

define KernelPackage/intree-mac80211
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=mac80211 from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-cfg80211 +hostapd-common
  KCONFIG:=CONFIG_MAC80211
  FILES:=$(LINUX_DIR)/net/mac80211/mac80211.ko
  AUTOLOAD:=$(call AutoProbe,mac80211)
endef
$(eval $(call KernelPackage,intree-mac80211))

define KernelPackage/intree-mt76-core
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=MediaTek mt76 core from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-mac80211
  KCONFIG:=CONFIG_MT76_CORE
  FILES:=$(LINUX_DIR)/drivers/net/wireless/mediatek/mt76/mt76.ko
endef
$(eval $(call KernelPackage,intree-mt76-core))

define KernelPackage/intree-mt76-connac
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=MediaTek mt76 connac library from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-mt76-core
  KCONFIG:=CONFIG_MT76_CONNAC_LIB
  FILES:=$(LINUX_DIR)/drivers/net/wireless/mediatek/mt76/mt76-connac-lib.ko
endef
$(eval $(call KernelPackage,intree-mt76-connac))

define KernelPackage/intree-mt7915e
  SUBMENU:=$(WIRELESS_INTREE_MENU)
  TITLE:=MediaTek MT7915e driver from the kernel cohort
  # Like upstream mt76, select the hostapd features used by wifi-scripts.
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) @PCI_SUPPORT +kmod-intree-mt76-connac +kmod-hwmon-core +mt7915-firmware +@DRIVER_11AC_SUPPORT +@DRIVER_11AX_SUPPORT $(if $(SC_INTREE_PCI_HOST_KMOD),+$(SC_INTREE_PCI_HOST_KMOD))
  KCONFIG:=CONFIG_MT7915E
  FILES:=$(LINUX_DIR)/drivers/net/wireless/mediatek/mt76/mt7915/mt7915e.ko
  AUTOLOAD:=$(call AutoProbe,mt7915e)
endef
$(eval $(call KernelPackage,intree-mt7915e))
