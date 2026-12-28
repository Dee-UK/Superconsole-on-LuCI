# MT7915 firmware for in-kernel mt7915e cohorts. Uses exactly the mt76 source that the
# pinned OpenWrt tree's package/kernel/mt76 downloads and verifies (same file, same
# PKG_MIRROR_HASH), and installs only the firmware files OpenWrt's kmod-mt7915-firmware
# installs. Nothing is compiled. Matches the accepted E5 Wi-Fi payload (heritage
# candidate83 to persistent85: mt76 2026.03.19~39c960c3).
include $(TOPDIR)/rules.mk

PKG_NAME:=mt7915-firmware
PKG_RELEASE:=1
PKG_SOURCE_PROTO:=git
PKG_SOURCE_URL:=https://github.com/openwrt/mt76
PKG_SOURCE_DATE:=2026-03-19
PKG_SOURCE_VERSION:=39c960c3ada558b4c2e7915772483d3731573d09
PKG_MIRROR_HASH:=7a9f8ea21eee5324e6638ace627dd305b3650ae6ca86109317d9ee83702140eb
PKG_SOURCE_SUBDIR:=mt76-2026.03.19~39c960c3
PKG_SOURCE:=$(PKG_SOURCE_SUBDIR).tar.zst
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)/$(PKG_SOURCE_SUBDIR)
PKG_LICENSE_FILES:=firmware/LICENSE

include $(INCLUDE_DIR)/package.mk

define Package/mt7915-firmware
  SECTION:=firmware
  CATEGORY:=Firmware
  TITLE:=MediaTek MT7915 firmware (mt76)
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/mt7915-firmware/install
	$(INSTALL_DIR) $(1)/lib/firmware/mediatek
	$(CP) $(PKG_BUILD_DIR)/firmware/mt7915_wa.bin $(PKG_BUILD_DIR)/firmware/mt7915_wm.bin \
		$(PKG_BUILD_DIR)/firmware/mt7915_rom_patch.bin $(1)/lib/firmware/mediatek/
endef

$(eval $(call BuildPackage,mt7915-firmware))
