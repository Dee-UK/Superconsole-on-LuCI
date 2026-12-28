# KernelPackages for a cohort's own MediaTek DSA switch modules (ADR-0015): the MT7530/MT7531
# switch driver and its MDIO front end, the MTK tag, the Lynxi PCS and the MediaTek gigabit
# PHYs. They package the cohort's existing modules from LINUX_DIR and nothing else; the DSA
# core (CONFIG_NET_DSA) is built into the cohort. The switch-dsa feature selects them; a
# target includes this file from its modules.mk and sets SC_INTREE_WIRELESS_TARGET (the
# shared target guard).
DSA_INTREE_MENU:=Network Devices (kernel cohort)

define KernelPackage/intree-mtk-phy-lib
  SUBMENU:=$(DSA_INTREE_MENU)
  TITLE:=MediaTek PHY library from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET)
  KCONFIG:=CONFIG_MTK_NET_PHYLIB
  FILES:=$(LINUX_DIR)/drivers/net/phy/mediatek/mtk-phy-lib.ko
  AUTOLOAD:=$(call AutoProbe,mtk-phy-lib,1)
endef
$(eval $(call KernelPackage,intree-mtk-phy-lib))

define KernelPackage/intree-mtk-ge
  SUBMENU:=$(DSA_INTREE_MENU)
  TITLE:=MediaTek gigabit Ethernet PHYs from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-mtk-phy-lib
  KCONFIG:=CONFIG_MEDIATEK_GE_PHY
  FILES:=$(LINUX_DIR)/drivers/net/phy/mediatek/mtk-ge.ko
  AUTOLOAD:=$(call AutoProbe,mtk-ge,1)
endef
$(eval $(call KernelPackage,intree-mtk-ge))

define KernelPackage/intree-pcs-mtk-lynxi
  SUBMENU:=$(DSA_INTREE_MENU)
  TITLE:=MediaTek Lynxi SGMII PCS from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET)
  KCONFIG:=CONFIG_PCS_MTK_LYNXI
  FILES:=$(LINUX_DIR)/drivers/net/pcs/pcs-mtk-lynxi.ko
  AUTOLOAD:=$(call AutoProbe,pcs-mtk-lynxi,1)
endef
$(eval $(call KernelPackage,intree-pcs-mtk-lynxi))

define KernelPackage/intree-dsa-tag-mtk
  SUBMENU:=$(DSA_INTREE_MENU)
  TITLE:=MediaTek DSA tag from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET)
  KCONFIG:=CONFIG_NET_DSA_TAG_MTK
  FILES:=$(LINUX_DIR)/net/dsa/tag_mtk.ko
  AUTOLOAD:=$(call AutoProbe,tag_mtk,1)
endef
$(eval $(call KernelPackage,intree-dsa-tag-mtk))

define KernelPackage/intree-dsa-mt7530
  SUBMENU:=$(DSA_INTREE_MENU)
  TITLE:=MediaTek MT7530/MT7531 DSA switch (MDIO) from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET) +kmod-intree-dsa-tag-mtk +kmod-intree-pcs-mtk-lynxi +kmod-intree-mtk-ge
  KCONFIG:=CONFIG_NET_DSA_MT7530 CONFIG_NET_DSA_MT7530_MDIO
  FILES:=$(LINUX_DIR)/drivers/net/dsa/mt7530.ko $(LINUX_DIR)/drivers/net/dsa/mt7530-mdio.ko
  AUTOLOAD:=$(call AutoProbe,mt7530 mt7530-mdio,2)
endef
$(eval $(call KernelPackage,intree-dsa-mt7530))
