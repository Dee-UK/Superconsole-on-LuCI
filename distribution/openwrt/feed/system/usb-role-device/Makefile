# Opt-in MTU3 handoff for recovery launchers. No service or gadget is enabled.
include $(TOPDIR)/rules.mk

PKG_NAME:=usb-role-device
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/usb-role-device
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Select device role on a declared MTU3 recovery controller
  DEPENDS:=+kernel-identity
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/usb-role-device/install
	$(INSTALL_DIR) $(1)/usr/libexec/superconsole
	$(INSTALL_BIN) ./files/usr/libexec/superconsole/usb-role-device $(1)/usr/libexec/superconsole/
endef

$(eval $(call BuildPackage,usb-role-device))
