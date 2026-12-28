# Common OpenWrt cellular-status LED adapter. Board wiring/palette is declarative.
include $(TOPDIR)/rules.mk
PKG_NAME:=superconsole-indicators
PKG_VERSION:=0.1.0
PKG_RELEASE:=6
PKG_LICENSE:=GPL-2.0-only
PKGARCH:=all
include $(INCLUDE_DIR)/package.mk

define Package/superconsole-indicators
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=Native cellular status indicators
  DEPENDS:=+lua
  EXTRA_DEPENDS:=libubus-lua (>=0), libuci-lua (>=0), luci-lib-nixio (>=0), luci-lib-jsonc (>=0), superconsole-core (>=0.2.0-r11)
endef

define Build/Compile
endef

define Package/superconsole-indicators/install
	$(CP) ./files/. $(1)/
endef

$(eval $(call BuildPackage,superconsole-indicators))
