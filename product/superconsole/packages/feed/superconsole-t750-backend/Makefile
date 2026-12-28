# Shared Quectel helpers. Keep the published package names for installed systems.
include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-t750-backend
PKG_VERSION:=1.0.0
PKG_RELEASE:=19
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

# Only Lua headers are needed to compile radio_flock. The existing image supplies
# the other runtime packages; retain their APK dependencies without rebuilding
# LuCI, radiod or proprietary modem runtime in the application SDK.
SC_T750_RUNTIME_DEPENDS:=luci-lib-nixio luci-lib-jsonc libubus-lua superconsole-radiod superconsole-edmfapp-snapshot-v1 superconsole-exploration-decoder-v1

define T750Package
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole T750 radio backend ($(1) SDK profile)
  DEPENDS:=+lua $(if $(filter 1,$(SDK)),,$(addprefix +,$(SC_T750_RUNTIME_DEPENDS) modem-runtime-$(1)))
  EXTRA_DEPENDS:=$(if $(filter 1,$(SDK)),$(subst $(space), (>=0)$(comma)$(space),$(strip $(SC_T750_RUNTIME_DEPENDS) modem-runtime-$(1))) (>=0))
endef

define Package/superconsole-t750-backend-e5
  $(call T750Package,rg500l)
endef

define Package/superconsole-t750-backend-y5
  $(call T750Package,rg600l)
endef

# The packages own the same paths. Keep the two sets of helper binaries isolated.
T750_PROFILES:=$(if $(CONFIG_PACKAGE_superconsole-t750-backend-e5),rg500l) $(if $(CONFIG_PACKAGE_superconsole-t750-backend-y5),rg600l)
T750_FLAGS_rg500l:=-DRADIO_PROFILE_RG500L
T750_FLAGS_rg600l:=-DRADIO_PROFILE_RG600L -Wl,-rpath,/usr/lib/modem-runtime/rg600l/lib:/usr/lib/modem-runtime/rg600l/usr/lib
T750_HELPERS:=radio-snapshot radio-config cellular-sdk cellular-ia cellular-roaming sms-read sms-write
T750_HARDEN:=-Wl,-z,relro,-z,now
HELPER_CFLAGS:=-std=c11 -Wall -Wextra -Wno-unused-function -Wno-misleading-indentation

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./src/. $(PKG_BUILD_DIR)/
endef

define Build/Compile
	$(foreach profile,$(T750_PROFILES), \
		mkdir -p $(PKG_BUILD_DIR)/$(profile) || exit 1; \
		$(foreach h,$(T750_HELPERS), \
			$(TARGET_CC) $(TARGET_CFLAGS) $(HELPER_CFLAGS) $(TARGET_LDFLAGS) $(T750_HARDEN) \
				$(T750_FLAGS_$(profile)) $(PKG_BUILD_DIR)/$(h).c -ldl -o $(PKG_BUILD_DIR)/$(profile)/$(h) || exit 1; \
		) \
	)
	$(TARGET_CC) $(TARGET_CFLAGS) -fPIC -shared $(TARGET_CPPFLAGS) $(TARGET_LDFLAGS) \
		$(PKG_BUILD_DIR)/radio-flock.c -o $(PKG_BUILD_DIR)/radio_flock.so
endef

define Package/superconsole-t750-backend-e5/conffiles
/etc/config/superconsole_cellular
endef

define T750Install
	$(INSTALL_DIR) $(1)/usr/lib/lua/superconsole $(1)/usr/libexec/superconsole $(1)/etc/uci-defaults
	$(INSTALL_DATA) ./lua/superconsole/*.lua $(1)/usr/lib/lua/superconsole/
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/radio_flock.so $(1)/usr/lib/lua/superconsole/
	$(INSTALL_BIN) $(addprefix $(PKG_BUILD_DIR)/$(2)/,$(T750_HELPERS)) $(1)/usr/libexec/superconsole/
	$(INSTALL_BIN) ./libexec/cellular-activate $(1)/usr/libexec/superconsole/
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./config/superconsole_cellular $(1)/etc/config/
	$(INSTALL_BIN) ./files/usr/libexec/superconsole/radio-engine $(1)/usr/libexec/superconsole/
	$(INSTALL_BIN) ./libexec/radio-job $(1)/usr/libexec/superconsole/
	$(INSTALL_DIR) $(1)/usr/libexec/rpcd $(1)/usr/share/rpcd/acl.d
	$(INSTALL_BIN) ./rpcd/superconsole.at $(1)/usr/libexec/rpcd/
	$(INSTALL_DATA) ./files/usr/share/rpcd/acl.d/superconsole-t750.json $(1)/usr/share/rpcd/acl.d/
endef

define Package/superconsole-t750-backend-y5/conffiles
/etc/config/superconsole_cellular
endef

define Package/superconsole-t750-backend-e5/install
	$(call T750Install,$(1),rg500l)
	$(INSTALL_BIN) ./files/etc/uci-defaults/40-superconsole-t750-capability $(1)/etc/uci-defaults/
endef

define Package/superconsole-t750-backend-y5/install
	$(call T750Install,$(1),rg600l)
endef

$(eval $(call BuildPackage,superconsole-t750-backend-e5))
$(eval $(call BuildPackage,superconsole-t750-backend-y5))
