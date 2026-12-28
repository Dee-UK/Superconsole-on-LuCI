# MT6890 family kernel packages: the cohort's modules only (ADR-0015).
SC_INTREE_WIRELESS_TARGET:=TARGET_mt6890
# PCIe host for the target's PCIe Wi-Fi (kmod-intree-mt7915e depends on it). Without it the
# MT7915 radios never enumerate: E5 candidate 3 (29 Nov) had the PHYs ready, no host driver.
SC_INTREE_PCI_HOST_KMOD:=kmod-intree-pcie-mediatek-colgin

define KernelPackage/intree-pcie-mediatek-colgin
  SUBMENU:=PCI support (kernel cohort)
  TITLE:=MediaTek MT6880/MT6890 PCIe host controller from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) @PCI_SUPPORT
  KCONFIG:=CONFIG_PCIE_MEDIATEK_COLGIN
  FILES:=$(LINUX_DIR)/drivers/misc/mediatek/pcie/pcie-mediatek-colgin.ko
  AUTOLOAD:=$(call AutoProbe,pcie-mediatek-colgin,1)
endef
$(eval $(call KernelPackage,intree-pcie-mediatek-colgin))

include $(TOPDIR)/target/linux/superconsole-common/modules-intree-wireless.mk
include $(TOPDIR)/target/linux/superconsole-common/modules-intree-input.mk
include $(TOPDIR)/target/linux/superconsole-common/modules-intree-dsa.mk

define KernelPackage/intree-aquantia
  SUBMENU:=Network Devices
  TITLE:=Aquantia PHY from the kernel cohort
  DEPENDS:=@TARGET_mt6890 +kmod-hwmon-core +LINUX_6_18:kmod-lib-crc-itu-t
  KCONFIG:=CONFIG_AQUANTIA_PHY
  FILES:=$(LINUX_DIR)/drivers/net/phy/aquantia/aquantia.ko
  AUTOLOAD:=$(call AutoLoad,15,aquantia)
endef
$(eval $(call KernelPackage,intree-aquantia))
