# E5-250MA device profile (design 08): declarative configuration only, no code.
include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-device-e5-250ma
PKG_VERSION:=1.0.0
PKG_RELEASE:=9
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

# A profile-only SDK build records runtime requirements without compiling their
# sources. Firmware builds select the same packages in OpenWrt.
SC_PROFILE_RUNTIME_DEPENDS:=superconsole-t750-backend-e5 luci-app-superconsole-system

define Package/superconsole-device-e5-250ma
  SECTION:=superconsole
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole device profile: E5-250MA
  # OpenWrt versions a plain provide (one owner at a time: the one-profile rule, design 08);
  # @ marks an unversioned virtual provide.
  PROVIDES:=@superconsole-device superconsole-device-slot
  DEPENDS:=$(if $(filter 1,$(SDK)),,$(addprefix +,$(SC_PROFILE_RUNTIME_DEPENDS) superconsole-indicators))
  EXTRA_DEPENDS:=superconsole-indicators (>=0.1.0-r6), superconsole-radiod (>=0.2.0-r47)
  EXTRA_DEPENDS+=$(if $(filter 1,$(SDK)),$(comma) $(subst $(space), (>=0)$(comma)$(space),$(SC_PROFILE_RUNTIME_DEPENDS)) (>=0))
endef

define Package/superconsole-device-e5-250ma/conffiles
/etc/config/superconsole_indicators
endef

define Build/Compile
endef

define Package/superconsole-device-e5-250ma/install
	$(INSTALL_DIR) $(1)/etc/rc.button
	$(INSTALL_BIN) ./files/etc/rc.button/BTN_8 $(1)/etc/rc.button/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/etc/uci-defaults/92-e5-antenna-search $(1)/etc/uci-defaults/
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/etc/config/superconsole_indicators $(1)/etc/config/
	$(INSTALL_DIR) $(1)/etc/superconsole
	# Root only: the T750 backend refuses a radio capability in any other directory mode.
	chmod 0700 $(1)/etc/superconsole
	$(INSTALL_DATA) ./files/etc/superconsole/device.json ./files/etc/superconsole/services $(1)/etc/superconsole/
endef

$(eval $(call BuildPackage,superconsole-device-e5-250ma))
