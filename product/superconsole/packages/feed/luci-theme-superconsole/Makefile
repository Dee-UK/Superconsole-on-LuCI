# SuperConsole theme: Footstrap 0.14.2 (Apache-2.0, https://github.com/VizzleTF/luci-theme-footstrap),
# the accepted Y5 baseline, with SuperConsole changes (product/superconsole/theme/PROVENANCE.json):
# the Overview route guard (Y5, 2 Nov 2026) and sidebar layout by default. Registers as the
# 'Footstrap' LuCI theme (/luci-static/footstrap) and selects it on first installation;
# Bootstrap stays installed. Sources: product/superconsole/theme (htdocs, root).
include $(TOPDIR)/rules.mk

LUCI_TITLE:=SuperConsole theme (Footstrap 0.14.2 derived)
LUCI_DEPENDS:=
LUCI_EXTRA_DEPENDS:=luci-base (>=0)
LUCI_PKGARCH:=all
PKG_VERSION:=0.14.2.2
PKG_RELEASE:=1
PKG_LICENSE:=Apache-2.0
PKG_MAINTAINER:=SuperConsole programme

# The upstream payload is already built: install it byte for byte. luci.mk's minifiers
# rewrote cascade.css (the '@layer' order statement lost its ';', so browsers dropped the
# stylesheet: an unstyled UI on the E5, 29 Nov) and two scripts.
LUCI_MINIFY_CSS:=0
LUCI_MINIFY_JS:=0

include $(TOPDIR)/feeds/luci/luci.mk

# call BuildPackage - OpenWrt buildroot signature
