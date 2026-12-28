# ER701 device profile (design 08): declarative configuration only, no code. Selects the
# shared mediatek-t830 radio provider (B-RAD-02) and the t830session connection backend
# (cellular-session v1); both reach the modem only through the T830 platform package.
# Also declares this board's T830 runtime inputs: the unit firmware's retained root, the
# modem firmware partition, the private NV copies (t830-runtime.conf) and the reader's
# library path (t830-radio.json). The family runtime package carries no board default.
include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-device-er701
PKG_VERSION:=1.0.0
PKG_RELEASE:=4
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/superconsole-device-er701
  SECTION:=superconsole
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole device profile: ER701
  # One profile per image (design 08).
  PROVIDES:=@superconsole-device superconsole-device-slot
  DEPENDS:=+superconsole-radiod
endef

define Build/Compile
endef

define Package/superconsole-device-er701/install
	$(INSTALL_DIR) $(1)/etc/superconsole
	chmod 0700 $(1)/etc/superconsole
	$(INSTALL_DATA) ./files/etc/superconsole/device.json $(1)/etc/superconsole/
	$(INSTALL_DIR) $(1)/usr/share/modem-runtime
	$(INSTALL_DATA) ./files/usr/share/modem-runtime/t830-runtime.conf ./files/usr/share/modem-runtime/t830-radio.json $(1)/usr/share/modem-runtime/
endef

$(eval $(call BuildPackage,superconsole-device-er701))
