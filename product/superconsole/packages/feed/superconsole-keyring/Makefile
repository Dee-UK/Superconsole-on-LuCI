# Public development trust only. Production uses a separate release identity.
include $(TOPDIR)/rules.mk
PKG_NAME:=superconsole-keyring
PKG_VERSION:=0.1.0
PKG_RELEASE:=1
PKG_LICENSE:=LicenseRef-SuperConsole-Private
include $(INCLUDE_DIR)/package.mk

define Package/superconsole-keyring
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole development APK verification key
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/superconsole-keyring/install
	$(INSTALL_DIR) $(1)/etc/apk/keys $(1)/usr/share/superconsole/signing
	$(INSTALL_DATA) ./files/superconsole-development.pub $(1)/etc/apk/keys/superconsole-development.pem
	$(INSTALL_DATA) ./files/public-identity.json $(1)/usr/share/superconsole/signing/development.json
endef

$(eval $(call BuildPackage,superconsole-keyring))
