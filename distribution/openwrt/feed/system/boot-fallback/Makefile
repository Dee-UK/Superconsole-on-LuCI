# Boot fallback anchor (SC-OWRT platform mechanism): on boot from the product slot, restore
# the board's declared recovery slot selection in the bootloader control block, so any later
# reset returns to the recovery slot whatever the loader's retry rule is (ER701:
# qualification/kernel/ER701-STARTUP-RECOVERY.md). Board parameters only; no device names.
# Ships disarmed: disarmed it only reads and records; writing is an approved trial operation.
include $(TOPDIR)/rules.mk

PKG_NAME:=boot-fallback
PKG_VERSION:=1.0.0
PKG_RELEASE:=5
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/boot-fallback
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Restore the declared recovery slot selection early in every product boot
  PKGARCH:=all
endef

define Package/boot-fallback/conffiles
/etc/config/boot_fallback
endef

define Build/Compile
endef

define Package/boot-fallback/install
	$(INSTALL_DIR) $(1)/etc/init.d $(1)/etc/config $(1)/usr/libexec/boot-fallback
	$(INSTALL_BIN) ./files/etc/init.d/boot-fallback $(1)/etc/init.d/
	$(INSTALL_CONF) ./files/etc/config/boot_fallback $(1)/etc/config/
	$(INSTALL_BIN) ./files/usr/libexec/boot-fallback/anchor $(1)/usr/libexec/boot-fallback/
	$(INSTALL_BIN) ./files/usr/libexec/boot-fallback/slots $(1)/usr/libexec/boot-fallback/
endef

$(eval $(call BuildPackage,boot-fallback))
