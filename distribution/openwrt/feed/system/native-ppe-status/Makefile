# Native PPE status adapter (SC-OWRT platform side of capability acceleration): reads the
# native PPE engine's standard ethtool statistics (platform/kernel/common/ppe/host,
# native_ppe_* fields) from whichever network device reports them, and the firewall4
# offload settings, and prints one JSON document for the SuperConsole core. Read-only.
# Engine field names stay here, never in core or presentation. No device names.
include $(TOPDIR)/rules.mk

PKG_NAME:=native-ppe-status
PKG_VERSION:=1.0.0
PKG_RELEASE:=3
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/native-ppe-status
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Read-only status of the native PPE hardware flow offload engine
  DEPENDS:=+ethtool +uci
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/native-ppe-status/install
	$(INSTALL_DIR) $(1)/usr/libexec/native-ppe $(1)/usr/libexec/superconsole
	$(LN) ../native-ppe/status $(1)/usr/libexec/superconsole/acceleration
	$(INSTALL_BIN) ./files/usr/libexec/native-ppe/status $(1)/usr/libexec/native-ppe/
endef

$(eval $(call BuildPackage,native-ppe-status))
