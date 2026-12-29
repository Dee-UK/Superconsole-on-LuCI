# SuperConsole radio engine: one binary, providers compiled in, chosen at start by
# /etc/superconsole/device.json (design 08 rev 2, B-RAD-04). Built in the OpenWrt SDK
# with OpenWrt's own Go toolchain (lang/golang). Source is the repository snapshot that
# the packages build stages into ./src.

include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-radiod
PKG_VERSION:=0.2.0
PKG_RELEASE:=51

PKG_LICENSE:=LicenseRef-SuperConsole-Private
PKG_MAINTAINER:=SuperConsole programme

PKG_BUILD_DEPENDS:=golang/host
PKG_BUILD_PARALLEL:=1
PKG_BUILD_FLAGS:=no-mips16

GO_PKG:=modemctl
GO_PKG_BUILD_PKG:=modemctl/cmd/superconsole-radiod

include $(INCLUDE_DIR)/package.mk
include $(TOPDIR)/feeds/packages/lang/golang/golang-package.mk

define Package/superconsole-radiod
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole radio engine
  DEPENDS:=$(GO_ARCH_DEPENDS)
  PROVIDES:=superconsole-radio-api-v3 superconsole-edmfapp-snapshot-v1 superconsole-exploration-decoder-v1
endef

define Package/superconsole-radiod/description
  The SuperConsole radio engine with T750, T830, ZTE and simulator providers compiled in.
  The device profile package selects the provider at start.
endef

# OpenWrt's native Go build (golang-package.mk) always uses cgo and external linking
# against the target musl, and strips binaries itself. The heritage engine was a static
# binary; on OpenWrt the musl-linked form is the native one and libc is always present.

# Local source: the packages build stages the repository snapshot into ./src.
# Build the four files embedded by the T750 driver before Go stages its sources.
# The link stub supplies only a SONAME at build time. The target supplies the ABI.
T750_DIR:=$(PKG_BUILD_DIR)/drivers/y5
define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)
	$(CP) ./src/. $(PKG_BUILD_DIR)/
	$(foreach name,cell-list-lock network-scan network-scan-native, \
		$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -std=c11 -D_DEFAULT_SOURCE -s \
			-o $(T750_DIR)/$(name).aarch64 $(T750_DIR)/modem/$(name).c -ldl || exit 1; \
	)
	$(TARGET_CC) $(TARGET_CFLAGS) -shared -fPIC -Wl,-soname,libmipc_msg.so \
		-o $(PKG_BUILD_DIR)/libmipc_msg.so $(T750_DIR)/modem/stub/mipc_stub.c
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -s \
		-o $(T750_DIR)/mipc-neighbours.aarch64 $(T750_DIR)/modem/mipc-neighbours.c -L$(PKG_BUILD_DIR) -lmipc_msg
endef

# The common MediaTek MIPC helpers, from the engine's own C source (standard headers only,
# no vendor code): the cell survey (mipc/helpers/network-scan-native.c) and the
# multi-cell list request (mipc/helpers/cell-lock-native.c).
# Platform packages whose control adapter runs a survey depend on it (modem-runtime-t830).
define Package/superconsole-mipc-scan
  SECTION:=utils
  CATEGORY:=SuperConsole
  TITLE:=SuperConsole MediaTek MIPC cell survey and cell list helpers
  DEPENDS:=@(aarch64) +libc
endef

define Package/superconsole-mipc-scan/description
  One bounded MIPC network survey, or one cell-list request, per call, run by a platform
  control adapter; prints the modem's reply frames as hex for the radio engine to decode.
endef

define Build/Compile
	$(call GoPackage/Build/Compile)
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -Wall -o $(PKG_BUILD_DIR)/mipc-network-scan \
		$(PKG_BUILD_DIR)/mipc/helpers/network-scan-native.c
	$(TARGET_CC) $(TARGET_CFLAGS) $(TARGET_LDFLAGS) -Wall -o $(PKG_BUILD_DIR)/mipc-cell-lock \
		$(PKG_BUILD_DIR)/mipc/helpers/cell-lock-native.c
endef

define Package/superconsole-mipc-scan/install
	$(INSTALL_DIR) $(1)/usr/libexec/superconsole
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/mipc-network-scan $(PKG_BUILD_DIR)/mipc-cell-lock $(1)/usr/libexec/superconsole/
endef

define Package/superconsole-radiod/install
	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) $(GO_PKG_BUILD_BIN_DIR)/superconsole-radiod $(1)/usr/sbin/
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./files/etc/init.d/superconsole-radiod $(1)/etc/init.d/
endef

$(eval $(call GoBinPackage,superconsole-radiod))
$(eval $(call BuildPackage,superconsole-radiod))

$(eval $(call BuildPackage,superconsole-mipc-scan))
