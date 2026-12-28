# PRIVATE platform runtime (owner approval 27 Nov 2026): the accepted Quectel RG500L modem
# userspace for MT6890 boards that carry an RG500L, separately versioned and selected only
# by a device profile. Never part of the common product or distribution baseline.
# Proprietary, not redistributable: built and stored only in approved private engineering
# storage (NAS CAS and private repository). See PROVENANCE.json.
#
# The payload is the accepted, hash-pinned e5-radio 1-r5 APK (private CAS input), unpacked
# with the SDK's own apk tool. Nothing is compiled. The accepted netifd handler and WAN
# defaults are not installed: the data session is owned by superconsole-radiod through the
# vendor-independent cellular-session contract (ADR-0016), whose qldatacall backend reads
# runtime.json. Other files keep their accepted paths (the vendor ELF interpreters need them).
# Owned supervisor corrections keep vendor PPE optional, publish native lifecycle
# state and check critical-child liveness throughout startup (patches/).
include $(TOPDIR)/rules.mk

PKG_NAME:=modem-runtime-rg500l
PKG_VERSION:=1.0.0
PKG_RELEASE:=6
PKG_LICENSE:=Proprietary
PKG_FLAGS:=nonshared

SC_PRIVATE_DIR ?=
SOURCE_APK:=$(SC_PRIVATE_DIR)/e5-radio-1-r5.apk
SOURCE_APK_SHA256:=1ba158ee8f0eca53f8f68f43a2f3272e6ebbd0a1060254dffff79e50e5d145fb
MOVED_TO_PLATFORM:=lib/netifd/proto/e5cell.sh etc/uci-defaults/90-e5-cellular-wan

# The payload is installed byte for byte. OpenWrt's post-install strip rewrote the vendor
# ELF files (libqlril.so 271449 -> 271361 bytes, code unchanged), so the SuperConsole SDK
# helpers, which pin the accepted library hash (E5 profile e5-qlril-c751236f), refused it
# (E5 candidate 4, 29 Nov). Release 3 keeps the accepted bytes.
STRIP:=:
RSTRIP:=:

include $(INCLUDE_DIR)/package.mk

define Package/modem-runtime-rg500l
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Quectel RG500L modem runtime (private, proprietary)
  # The generic SDK packages these unchanged ARM64 runtime bytes; actual images
  # retain the SoC selection guard and their declared device profile.
  # The SDK needs only the runtime dependency below. Image builds also select the provider.
  DEPENDS:=$(if $(SDK),,@TARGET_mt6890 +superconsole-radiod)
  EXTRA_DEPENDS:=superconsole-radiod (>=0.2.0-r10)
endef

define Package/modem-runtime-rg500l/description
  Proprietary RG500L modem userspace (CCCI/NVRAM/RIL/netagent and QL data-call client)
  with its procd supervisor and thermal guard. Requires ARMv8.2-A (Cortex-A55) as
  supplied. Private: not for redistribution.
endef

define Build/Prepare
	test -n "$(SC_PRIVATE_DIR)" && test -f "$(SOURCE_APK)"
	echo "$(SOURCE_APK_SHA256)  $(SOURCE_APK)" | sha256sum -c -
	rm -rf $(PKG_BUILD_DIR) && mkdir -p $(PKG_BUILD_DIR)/payload
	$(STAGING_DIR_HOST)/bin/apk extract --allow-untrusted --destination $(PKG_BUILD_DIR)/payload $(SOURCE_APK)
	cd $(PKG_BUILD_DIR)/payload && rm -f $(MOVED_TO_PLATFORM)
	patch -d $(PKG_BUILD_DIR)/payload -p1 --forward --no-backup-if-mismatch < ./patches/001-ppe-modules-optional.patch
	patch -d $(PKG_BUILD_DIR)/payload -p1 --forward --no-backup-if-mismatch < ./patches/002-native-lifecycle.patch
	patch -d $(PKG_BUILD_DIR)/payload -p1 --forward --no-backup-if-mismatch < ./patches/003-startup-child-supervision.patch
	patch -d $(PKG_BUILD_DIR)/payload -p1 --forward --no-backup-if-mismatch < ./patches/004-whitelist-restore.patch
endef

define Build/Compile
endef

define Package/modem-runtime-rg500l/install
	$(CP) $(PKG_BUILD_DIR)/payload/. $(1)/
	$(INSTALL_DIR) $(1)/usr/libexec/e5-radio
	$(INSTALL_DATA) ./files/usr/libexec/e5-radio/supervise.sh $(1)/usr/libexec/e5-radio/
	$(INSTALL_DIR) $(1)/usr/libexec/modem-runtime
	$(INSTALL_BIN) ./files/usr/libexec/modem-runtime/whitelist $(1)/usr/libexec/modem-runtime/
	$(INSTALL_DIR) $(1)/usr/share/modem-runtime
	$(INSTALL_DATA) ./files/usr/share/modem-runtime/runtime.json $(1)/usr/share/modem-runtime/
endef

$(eval $(call BuildPackage,modem-runtime-rg500l))
