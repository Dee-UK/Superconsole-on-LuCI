include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-device-y5-210mu
PKG_VERSION:=1.0.0
PKG_RELEASE:=4
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/superconsole-device-y5-210mu
  SECTION:=superconsole
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole device profile: Y5-210MU
  PROVIDES:=@superconsole-device superconsole-device-slot
  DEPENDS:=+superconsole-cellular-netifd +superconsole-t750-backend-y5
endef

define Build/Compile
endef

define Package/superconsole-device-y5-210mu/install
	$(INSTALL_DIR) $(1)/etc/superconsole
	chmod 0700 $(1)/etc/superconsole
	$(INSTALL_DATA) ./files/device.json $(1)/etc/superconsole/
endef

$(eval $(call BuildPackage,superconsole-device-y5-210mu))
