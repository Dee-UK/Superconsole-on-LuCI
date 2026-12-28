# USB recovery link (SC-OWRT platform mechanism): a configfs gadget on the board's device
# controller with a serial console (ACM, ttyGS0) and an isolated IPv4 management link (ECM,
# usb0, 192.168.87.1/30, one DHCP lease, SSH and DHCP only, no forwarding/DNS/gateway).
# A second way into a unit whose Ethernet does not come up. Board parameters only
# (/lib/usb-recovery/<board>.conf); boards without one are untouched.
include $(TOPDIR)/rules.mk

PKG_NAME:=usb-recovery
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/usb-recovery
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Isolated USB recovery console and management link (configfs ACM+ECM)
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/usb-recovery/install
	$(INSTALL_DIR) $(1)/etc/init.d $(1)/etc/uci-defaults $(1)/usr/libexec/usb-recovery
	$(INSTALL_BIN) ./files/etc/init.d/usb-recovery $(1)/etc/init.d/
	$(INSTALL_BIN) ./files/etc/uci-defaults/25_usb_recovery $(1)/etc/uci-defaults/
	$(INSTALL_BIN) ./files/usr/libexec/usb-recovery/gadget $(1)/usr/libexec/usb-recovery/
endef

$(eval $(call BuildPackage,usb-recovery))
