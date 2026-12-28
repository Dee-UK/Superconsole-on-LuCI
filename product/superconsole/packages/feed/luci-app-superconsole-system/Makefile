# The SuperConsole product beyond the cellular application, reused from the accepted E5
# composition (persistent94, 26 Nov 2026): Status Overview with Resources and Device &
# Firmware, live handoff information and optional hardware controls. Files are
# installed exactly as recorded in product/superconsole/system-ui/PROVENANCE.json (its
# 'changes' list the adaptations). Standard administration stays with LuCI.
include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-superconsole-system
PKG_VERSION:=0.3.2
PKG_RELEASE:=22
PKG_LICENSE:=LicenseRef-SuperConsole-Private

include $(INCLUDE_DIR)/package.mk

# Only diagnostic-run is compiled here, against libc. Keep image dependency
# selection intact; the SDK records these runtime dependencies in the APK without
# rebuilding LuCI and its target libraries.
SC_SYSTEM_RUNTIME_DEPENDS:=luci-base luci-mod-system luci-mod-status lua luci-lib-nixio luci-lib-jsonc libubus-lua libuci-lua luci-lua-runtime

define Package/luci-app-superconsole-system
  SECTION:=luci
  CATEGORY:=LuCI
  TITLE:=SuperConsole system views (overview, system, network)
  # A versioned APK provide transfers ownership and satisfies older device profiles.
  PROVIDES:=luci-app-superconsole-heritage
  DEPENDS:=+libc $(if $(filter 1,$(SDK)),,$(addprefix +,$(SC_SYSTEM_RUNTIME_DEPENDS)))
  EXTRA_DEPENDS:=$(if $(filter 1,$(SDK)),$(subst $(space), (>=0)$(comma)$(space),$(strip $(SC_SYSTEM_RUNTIME_DEPENDS))) (>=0))
endef

# Build the Terminal's bounded command runner from source.
define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(CP) ./src/. $(PKG_BUILD_DIR)/
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -Wl,-z,relro,-z,now \
		$(PKG_BUILD_DIR)/diagnostic-run.c -o $(PKG_BUILD_DIR)/diagnostic-run
endef

define Package/luci-app-superconsole-system/install
	$(CP) ./root/. $(1)/
	$(INSTALL_DIR) $(1)/usr/libexec/superconsole
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/diagnostic-run $(1)/usr/libexec/superconsole/
endef

$(eval $(call BuildPackage,luci-app-superconsole-system))
