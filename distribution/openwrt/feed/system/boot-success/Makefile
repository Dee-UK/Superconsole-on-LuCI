# Native boot-success consumer (KR-11, SC-OWRT): a procd one-shot that checks the image's
# declared success milestones and, only when armed, acknowledges the boot through the
# kernel's logical NVMEM provider (one zero byte; the kernel derives the slot and owns the
# protected NAND operation). Ships disarmed: disarmed, it never opens the provider.
include $(TOPDIR)/rules.mk

PKG_NAME:=boot-success
PKG_VERSION:=1.0.0
PKG_RELEASE:=2
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/boot-success
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Boot-success acknowledgement through the kernel's logical NVMEM provider
  DEPENDS:=+jshn
  PKGARCH:=all
endef

define Package/boot-success/conffiles
/etc/config/boot_success
endef

define Build/Compile
endef

define Package/boot-success/install
	$(INSTALL_DIR) $(1)/etc/init.d $(1)/etc/config $(1)/usr/libexec/boot-success
	$(INSTALL_BIN) ./files/etc/init.d/boot-success $(1)/etc/init.d/
	$(INSTALL_CONF) ./files/etc/config/boot_success $(1)/etc/config/
	$(INSTALL_BIN) ./files/usr/libexec/boot-success/check $(1)/usr/libexec/boot-success/
	$(INSTALL_BIN) ./files/usr/libexec/boot-success/retries $(1)/usr/libexec/boot-success/
endef

$(eval $(call BuildPackage,boot-success))
