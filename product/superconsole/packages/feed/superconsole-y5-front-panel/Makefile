# Y5-210MU front-panel two-digit display (design 08): declarative config and a
# kernel module-load entry only, no code. The common superconsole-indicators
# service provides the numeric consumer; this package supplies the Y5 display
# profile and loads the native TM1646 auxdisplay driver that ships in the running
# Y5 kernel cohort but has no OF modalias to coldplug on its own.
include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-y5-front-panel
PKG_VERSION:=1.0.0
PKG_RELEASE:=2
PKG_LICENSE:=GPL-2.0-only
PKGARCH:=all

include $(INCLUDE_DIR)/package.mk

define Package/superconsole-y5-front-panel
  SECTION:=superconsole
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole Y5-210MU front-panel two-digit display
  DEPENDS:=+superconsole-indicators
  EXTRA_DEPENDS:=superconsole-indicators (>=0.1.0-r5)
endef

define Package/superconsole-y5-front-panel/conffiles
/etc/config/superconsole_indicators
/etc/config/superconsole_display
endef

define Build/Compile
endef

define Package/superconsole-y5-front-panel/install
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/etc/config/* $(1)/etc/config/
	$(INSTALL_DIR) $(1)/etc/modules.d
	$(INSTALL_DATA) ./files/etc/modules.d/30-tm1646-display $(1)/etc/modules.d/
endef

$(eval $(call BuildPackage,superconsole-y5-front-panel))
