# Common cellular WAN for netifd (cellular-session v1, ADR-0016). Client of
# superconsole-radiod; vendor backends are selected by the device profile. Creates the
# board-declared cellular wan interface (config_generate cannot: no device).
include $(TOPDIR)/rules.mk

PKG_NAME:=superconsole-cellular-netifd
PKG_VERSION:=1.2.0
PKG_RELEASE:=13
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/superconsole-cellular-netifd
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Cellular WAN protocol for netifd (cellular-session v1 client)
  DEPENDS:=+netifd +jshn +superconsole-radiod +firewall4 +ip-full
  EXTRA_DEPENDS:=superconsole-radiod (>=0.2.0-r9)
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/superconsole-cellular-netifd/install
	$(INSTALL_DIR) $(1)/www/luci-static/resources/protocol
	$(INSTALL_DATA) ./files/www/luci-static/resources/protocol/cellular.js $(1)/www/luci-static/resources/protocol/
	$(INSTALL_DATA) ./files/www/luci-static/resources/protocol/scpassthrough.js $(1)/www/luci-static/resources/protocol/
	$(INSTALL_DIR) $(1)/lib/netifd/proto
	$(INSTALL_BIN) ./files/lib/netifd/proto/cellular.sh $(1)/lib/netifd/proto/
	$(INSTALL_BIN) ./files/lib/netifd/proto/scpassthrough.sh $(1)/lib/netifd/proto/
	$(INSTALL_DIR) $(1)/usr/libexec
	$(INSTALL_BIN) ./files/usr/libexec/cellular-handoff-monitor ./files/usr/libexec/cellular-session-monitor $(1)/usr/libexec/
	$(INSTALL_DIR) $(1)/lib/functions
	$(INSTALL_DATA) ./files/lib/functions/sc-handoff-dhcp.sh $(1)/lib/functions/
	$(foreach chain,input forward dstnat srcnat, \
		$(INSTALL_DIR) $(1)/usr/share/nftables.d/chain-pre/$(chain); \
		ln -s /var/run/cellular/handoff/$(chain).nft $(1)/usr/share/nftables.d/chain-pre/$(chain)/10-sc-handoff.nft; \
	)
	$(INSTALL_DIR) $(1)/usr/share/nftables.d/ruleset-post
	ln -s /var/run/cellular/handoff/bridge.nft $(1)/usr/share/nftables.d/ruleset-post/10-sc-handoff.nft
	$(INSTALL_DIR) $(1)/etc/hotplug.d/iface
	$(INSTALL_DATA) ./files/etc/hotplug.d/iface/30-cellular-handoff $(1)/etc/hotplug.d/iface/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/etc/uci-defaults/90-superconsole-cellular-wan $(1)/etc/uci-defaults/
endef

$(eval $(call BuildPackage,superconsole-cellular-netifd))
