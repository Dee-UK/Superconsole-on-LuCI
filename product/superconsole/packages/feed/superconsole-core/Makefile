# Common ucode policy. Runtime services are added here as they are qualified.
include $(TOPDIR)/rules.mk
PKG_NAME:=superconsole-core
PKG_VERSION:=0.2.0
PKG_RELEASE:=27
PKG_LICENSE:=LicenseRef-SuperConsole-Private
PKG_MAINTAINER:=SuperConsole programme
PKGARCH:=all
include $(INCLUDE_DIR)/package.mk

define Package/superconsole-core
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole common core policy
  PROVIDES:=superconsole-core-api-v1 superconsole-exploration-api-v1 superconsole-connection-details-v1
  DEPENDS:=+ucode
  # Runtime-only (nothing is compiled against them): apk-level dependencies, selected in
  # the distribution by feature-config/superconsole.config.
  EXTRA_DEPENDS:=ucode-mod-fs (>=2026.01.16), ucode-mod-socket (>=2026.01.16), ucode-mod-uloop (>=2026.01.16), ucode-mod-uci (>=2026.01.16), ucode-mod-ubus (>=2026.01.16), rpcd (>=2026.10.04), rpcd-mod-ucode (>=2026.10.04)
endef

define Package/superconsole-core/description
  Device-independent capability composition and job transition policy in ucode.
  Capability-driven radio, cellular, SIM profiles and platform RPC policy.
  State changes require their declared write ACL and provider confirmation.
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)
	$(CP) ./src/. $(PKG_BUILD_DIR)/
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/superconsole-core/install
	$(INSTALL_DIR) $(1)/usr/share/ucode/superconsole
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/lib/capabilities.uc $(PKG_BUILD_DIR)/lib/job-policy.uc $(1)/usr/share/ucode/superconsole/
	$(INSTALL_DIR) $(1)/usr/share/rpcd/ucode $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/rpc/superconsole.uc $(1)/usr/share/rpcd/ucode/
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/acl/superconsole-read.json $(PKG_BUILD_DIR)/acl/superconsole-write.json $(1)/usr/share/rpcd/acl.d/
endef

$(eval $(call BuildPackage,superconsole-core))
