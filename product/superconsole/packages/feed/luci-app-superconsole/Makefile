# Common SuperConsole LuCI views (product/superconsole/ui), capability-driven: every page
# is gated on superconsole.system.get_capabilities and reads contract v3 through
# superconsole-core's rpcd plugin. No device-specific code; no modem access.
include $(TOPDIR)/rules.mk

LUCI_TITLE:=SuperConsole cellular views (capability-driven)
# Runtime-only (nothing is compiled against them): apk-level dependencies, so that the
# SDK does not rebuild luci-base's target closure. The distribution selects both.
# LuCI snapshot builds version luci-base as 0.<date>.<secs>, hence the open lower bound.
LUCI_DEPENDS:=
LUCI_EXTRA_DEPENDS:=luci-base (>=0), superconsole-core (>=0.2.0), superconsole-core-api-v1 (>=0), superconsole-exploration-api-v1 (>=0), superconsole-connection-details-v1 (>=0)
LUCI_PKGARCH:=all
PKG_VERSION:=0.6.3
PKG_RELEASE:=25
PKG_LICENSE:=LicenseRef-SuperConsole-Private
PKG_MAINTAINER:=SuperConsole programme

# Served exactly as reviewed and tested: the UI tests run these sources, and a page fault on a
# unit can be checked by hash against Git (the minifier rewrote every script, 30 Nov).
LUCI_MINIFY_JS:=0
LUCI_MINIFY_CSS:=0

include $(TOPDIR)/feeds/luci/luci.mk

# call BuildPackage - OpenWrt buildroot signature
