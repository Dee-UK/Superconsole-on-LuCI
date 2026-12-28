# Optional for retained hosts which supply the vendor hwnat utility and device.
include $(TOPDIR)/rules.mk

PKG_NAME:=legacy-hnat-status
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/legacy-hnat-status
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Read-only legacy HNAT hardware flow status
  CONFLICTS:=native-ppe-status
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/legacy-hnat-status/install
	$(INSTALL_DIR) $(1)/usr/libexec/superconsole
	$(INSTALL_BIN) ./files/usr/libexec/superconsole/acceleration $(1)/usr/libexec/superconsole/
endef

$(eval $(call BuildPackage,legacy-hnat-status))
