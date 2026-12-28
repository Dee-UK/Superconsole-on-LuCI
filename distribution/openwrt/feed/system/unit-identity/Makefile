# Stable per-unit identity (open): RTL8189ES RAM calibration built from label-addressed eMMC
# factory records (1.4.0), installed in native preinit before the driver probes (1.5.0: request_firmware_direct never raises the firmware hotplug event); factory bridge and Wi-Fi identities kept; Ethernet ports
# from explicit stock addresses or SC-KERNEL's domain-separated-local-v1 derivation; native
# board.d/UCI, read-only factory access. No unit values in firmware. The bridge address is
# applied to its UCI device section by uci-defaults (netifd applies board.json addresses to
# physical ports only; E5 candidate 3, 29 Nov).
include $(TOPDIR)/rules.mk

PKG_NAME:=unit-identity
PKG_VERSION:=1.5.0
PKG_RELEASE:=2
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/unit-identity
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Per-unit identity and wireless calibration from the read-only factory partition
  DEPENDS:=+jshn
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/unit-identity/install
	$(INSTALL_DIR) $(1)/etc/board.d
	$(INSTALL_BIN) ./files/etc/board.d/04_unit_identity $(1)/etc/board.d/
	$(INSTALL_DIR) $(1)/lib/unit-identity $(1)/etc/hotplug.d/firmware
	$(INSTALL_DATA) ./files/lib/unit-identity/factory.sh ./files/lib/unit-identity/rtl8189es.sh $(1)/lib/unit-identity/
	$(INSTALL_BIN) ./files/etc/hotplug.d/firmware/10-unit-calibration $(1)/etc/hotplug.d/firmware/
	$(INSTALL_BIN) ./files/etc/hotplug.d/firmware/11-rtl8189es-calibration $(1)/etc/hotplug.d/firmware/
	$(INSTALL_DIR) $(1)/lib/preinit
	$(INSTALL_DATA) ./files/lib/preinit/81_unit_rtl8189es_calibration $(1)/lib/preinit/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/etc/uci-defaults/15_unit_identity_bridge $(1)/etc/uci-defaults/
endef

$(eval $(call BuildPackage,unit-identity))
