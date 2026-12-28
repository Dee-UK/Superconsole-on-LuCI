# T830 modem runtime, owned part, for MT6990 boards that carry a T830; selected only by a
# device profile (modem_runtime). The capability-gated procd supervisor (modem-t830) starts
# the unit firmware's vendor daemons from the root a board declares in
# /usr/share/modem-runtime/t830-runtime.conf (device package; no family default), inside its
# own mount namespace, and publishes READY; the session, radio-read and radio-control
# adapters serve superconsole-radiod's t830session backend and mediatek-t830 provider
# through the owned workers (superconsole-t830-helpers), entering that namespace. No vendor
# code is in this package: vendor binaries and libraries stay unit-firmware inputs
# (licence review). Without the declared root the supervisor reports unavailable.
include $(TOPDIR)/rules.mk

PKG_NAME:=modem-runtime-t830
PKG_VERSION:=0.1.0
PKG_RELEASE:=27
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/modem-runtime-t830
  SECTION:=net
  CATEGORY:=Network
  TITLE:=MediaTek T830 modem runtime supervisor and adapters
  DEPENDS:=$(if $(SDK),,@TARGET_mt6990) +superconsole-radiod +superconsole-mipc-scan +superconsole-t830-helpers +unshare +nsenter
endef

define Package/modem-runtime-t830/description
  Owned supervisor and radiod adapters for the T830 modem. The vendor runtime is the
  unit firmware's, at the declared root; nothing vendor is packaged.
endef

define Build/Compile
endef

define Package/modem-runtime-t830/install
	# B-RAD-02 platform declaration (PR #54): the reader is the radio-read adapter below and
	# the pinned MIPC library; without admitted island read programs the provider fails
	# closed (structured unavailable).
	$(INSTALL_DIR) $(1)/usr/share/modem-runtime
	$(INSTALL_DATA) ./files/usr/share/modem-runtime/t830-session.json $(1)/usr/share/modem-runtime/
	# Typed control operations (SIM slot, scan, whitelist, cell list) through radio-control.
	$(INSTALL_DATA) ./files/usr/share/modem-runtime/t830-control.json $(1)/usr/share/modem-runtime/
	$(INSTALL_DIR) $(1)/usr/libexec/modem-t830 $(1)/etc/init.d
	$(INSTALL_BIN) ./files/usr/libexec/modem-t830/supervise ./files/usr/libexec/modem-t830/session ./files/usr/libexec/modem-t830/radio-read ./files/usr/libexec/modem-t830/radio-control $(1)/usr/libexec/modem-t830/
	$(INSTALL_DATA) ./files/usr/libexec/modem-t830/island.sh $(1)/usr/libexec/modem-t830/
	$(INSTALL_BIN) ./files/etc/init.d/modem-t830 $(1)/etc/init.d/
	# The provider's per-unit state (change gate, journal, SMS records) survives upgrades
	# and the settings backup (sysupgrade -b).
	$(INSTALL_DIR) $(1)/lib/upgrade/keep.d
	$(INSTALL_DATA) ./files/lib/upgrade/keep.d/modem-runtime-t830 $(1)/lib/upgrade/keep.d/
endef

$(eval $(call BuildPackage,modem-runtime-t830))
