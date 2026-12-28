# Upstream signed wireless regulatory database, for cohorts built with
# CONFIG_CFG80211_REQUIRE_SIGNED_REGDB=y: regulatory.db and regulatory.db.p7s exactly as
# released and signed upstream (the pair the SC-KERNEL wireless-firmware contract pins).
# OpenWrt's wireless-regdb regenerates regulatory.db from a patched db.txt for backports
# cfg80211, which does not verify signatures; that file would not match the signature, so
# the in-kernel stack would reject it. Same source file and PKG_HASH as the pinned
# package/firmware/wireless-regdb; the two packages are alternatives.
include $(TOPDIR)/rules.mk

PKG_NAME:=wireless-regdb-signed
PKG_VERSION:=2026.09.03
PKG_RELEASE:=1
PKG_SOURCE:=wireless-regdb-$(PKG_VERSION).tar.xz
PKG_SOURCE_URL:=@KERNEL/software/network/wireless-regdb/
PKG_HASH:=b22e0901227b820cd1c280abe681a15b773a5103a5e10dc442e94ebb34cbf58d
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)/wireless-regdb-$(PKG_VERSION)
PKG_LICENSE:=ISC

include $(INCLUDE_DIR)/package.mk

define Package/wireless-regdb-signed
  SECTION:=firmware
  CATEGORY:=Firmware
  TITLE:=Wireless regulatory database, upstream signed
  CONFLICTS:=wireless-regdb
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/wireless-regdb-signed/install
	$(INSTALL_DIR) $(1)/lib/firmware
	$(CP) $(PKG_BUILD_DIR)/regulatory.db $(PKG_BUILD_DIR)/regulatory.db.p7s $(1)/lib/firmware/
endef

$(eval $(call BuildPackage,wireless-regdb-signed))
