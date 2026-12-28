# Y5 RG600L private ABI closure for offline loader verification.
# The same verified payload is used by the Y5 cellular profile.
include $(TOPDIR)/rules.mk

PKG_NAME:=modem-runtime-rg600l
PKG_VERSION:=1.0.0
PKG_RELEASE:=12
PKG_LICENSE:=Proprietary
PKG_FLAGS:=nonshared
STRIP:=:
RSTRIP:=:

APN_SOURCE:=$(SC_PRIVATE_DIR)/e5-radio-1-r5.apk
APN_SOURCE_SHA256:=1ba158ee8f0eca53f8f68f43a2f3272e6ebbd0a1060254dffff79e50e5d145fb
APN_FILE_SHA256:=519a7b75961f12d938fe21dd5da1ee29b64bd39b4ad47d994d696ae6cc6b81e1

include $(INCLUDE_DIR)/package.mk

define Package/modem-runtime-rg600l
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Y5 RG600L modem runtime (private, proprietary)
  DEPENDS:=$(if $(SDK),,@TARGET_mt6890) +libgcc +libjson-c +blkid +jsonfilter +ubus
endef

define Build/Prepare
	python3 -I ./stage-runtime.py ./r43-runtime-reference.json \
		"$(SC_PRIVATE_DIR)/y5-r43-runtime-reference.tar" "$(PKG_BUILD_DIR)/payload"
	echo "$(APN_SOURCE_SHA256)  $(APN_SOURCE)" | sha256sum -c -
	mkdir -p $(PKG_BUILD_DIR)/apn-reference
	$(STAGING_DIR_HOST)/bin/apk extract --allow-untrusted --destination $(PKG_BUILD_DIR)/apn-reference $(APN_SOURCE)
	echo "$(APN_FILE_SHA256)  $(PKG_BUILD_DIR)/apn-reference/etc/default_apn.json" | sha256sum -c -
endef

define Build/Compile
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) $(FPIC) -std=gnu11 -Wall -Wextra -Werror \
		-fvisibility=hidden -shared $(TARGET_LDFLAGS) \
		-o $(PKG_BUILD_DIR)/libql-param-adapter.so ./src/ql-param-adapter.c
	$(TARGET_CC) $(TARGET_CPPFLAGS) $(TARGET_CFLAGS) -std=gnu11 -Wall -Wextra -Werror \
		$(TARGET_LDFLAGS) -o $(PKG_BUILD_DIR)/rg600l-eif-confirm ./src/eif-confirm.c -lpthread
endef

define Package/modem-runtime-rg600l/install
	$(INSTALL_DIR) $(1)/usr/lib/modem-runtime/rg600l
	$(CP) $(PKG_BUILD_DIR)/payload/. $(1)/usr/lib/modem-runtime/rg600l/
	# Publish the three established SDK identities at the paths used by the
	# common helpers. Legacy SONAMEs remain isolated in the private runtime.
	for lib in libqlril.so libqlnet.so libmipc_msg.so; do \
		ln $(1)/usr/lib/modem-runtime/rg600l/usr/lib/$$$$lib $(1)/usr/lib/$$$$lib || exit 1; \
	done
	$(INSTALL_DIR) $(1)/usr/lib/superconsole
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/libql-param-adapter.so $(1)/usr/lib/superconsole/
	$(INSTALL_DIR) $(1)/usr/libexec/superconsole $(1)/usr/share/superconsole
	$(INSTALL_BIN) ./storage-plan.sh $(1)/usr/libexec/superconsole/y5-storage-plan
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/rg600l-eif-confirm $(1)/usr/libexec/superconsole/
	$(INSTALL_DATA) ./storage.tsv $(1)/usr/share/superconsole/y5-storage.tsv
	$(INSTALL_BIN) ./files/rg600l-exec ./files/y5-ql-datacall ./files/y5-mipc-wan-cli ./files/y5-modem-ready $(1)/usr/libexec/superconsole/
	$(INSTALL_DIR) $(1)/etc/init.d $(1)/usr/share/modem-runtime
	$(INSTALL_BIN) ./files/y5-modem ./files/y5-modem-radio $(1)/etc/init.d/
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/apn-reference/etc/default_apn.json $(1)/etc/default_apn.json
	$(INSTALL_DATA) ./files/runtime.json $(1)/usr/share/modem-runtime/
endef

$(eval $(call BuildPackage,modem-runtime-rg600l))
