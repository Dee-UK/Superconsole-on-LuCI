# Owned MIPC workers, independent of the old device initializer or Linux network policy.
# Proprietary ABI headers are a pinned private compile input; neither headers nor vendor
# libraries are installed. The runtime adapter supplies the unit firmware's MIPC library.
include $(TOPDIR)/rules.mk
PKG_NAME:=superconsole-t830-helpers
PKG_VERSION:=0.1.0
PKG_RELEASE:=2
PKG_LICENSE:=LicenseRef-SuperConsole-Private
include $(INCLUDE_DIR)/package.mk

define Package/superconsole-t830-helpers
  SECTION:=net
  CATEGORY:=Network
  TITLE:=SuperConsole T830 owned modem transport workers
  DEPENDS:=@(aarch64) +libc +libgcc
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)/abi
	$(CP) ./src/. $(PKG_BUILD_DIR)/
	test -n "$(SC_PRIVATE_DIR)" && test -d "$(SC_PRIVATE_DIR)/t830-abi/include"
	$(CP) $(SC_PRIVATE_DIR)/t830-abi/include $(PKG_BUILD_DIR)/abi/
	cd $(PKG_BUILD_DIR)/abi && sha256sum -c $(CURDIR)/abi.sha256
endef

SC_T830_API_REFERENCE:=5d71d696e468ed57fd7fc8fbdfa2485e3cdc9e53b67e0f2858d0b3553f6575c5
SC_T830_INCLUDES=-D_LINUX -DSC_API_REFERENCE=\"$(SC_T830_API_REFERENCE)\" -I$(PKG_BUILD_DIR)/abi/include/msg -I$(PKG_BUILD_DIR)/abi/include/common -I$(PKG_BUILD_DIR)/observer -I$(PKG_BUILD_DIR)/session

define Build/Compile
	$(TARGET_CC) $(TARGET_CFLAGS) $(SC_T830_INCLUDES) $(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/t830-observer $(PKG_BUILD_DIR)/observer/main.c $(PKG_BUILD_DIR)/observer/observer.c -ldl
	$(TARGET_CC) $(TARGET_CFLAGS) $(SC_T830_INCLUDES) $(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/t830-session $(PKG_BUILD_DIR)/session/main.c $(PKG_BUILD_DIR)/session/session.c $(PKG_BUILD_DIR)/observer/observer.c -ldl
	$(TARGET_CC) $(TARGET_CFLAGS) $(SC_T830_INCLUDES) $(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/t830-radio-at $(PKG_BUILD_DIR)/radio/at-worker.c -ldl
	$(TARGET_CC) $(TARGET_CFLAGS) $(SC_T830_INCLUDES) $(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/t830-measurements $(PKG_BUILD_DIR)/radio/measurements.c -ldl
endef

define Package/superconsole-t830-helpers/install
	$(INSTALL_DIR) $(1)/usr/libexec/modem-t830/workers
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/t830-observer $(PKG_BUILD_DIR)/t830-session $(PKG_BUILD_DIR)/t830-radio-at $(PKG_BUILD_DIR)/t830-measurements $(1)/usr/libexec/modem-t830/workers/
endef
$(eval $(call BuildPackage,superconsole-t830-helpers))
