# Runtime kernel identity (SC-KERNEL contract v3 kernel-notes): the image records the
# SHA-256 of the admitted cohort's standard kernel notes (ELF .notes: GNU build-id and
# release notes) and checks /sys/kernel/notes against it in native preinit. The release
# string alone is not an identity. Common to every device; the cohort is the one the
# distribution recipe staged (SC_KERNEL_COHORT).
include $(TOPDIR)/rules.mk

PKG_NAME:=kernel-identity
PKG_VERSION:=1.0.0
PKG_RELEASE:=1
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/kernel-identity
  SECTION:=base
  CATEGORY:=Base system
  TITLE:=Check the running kernel against the admitted cohort's kernel notes
endef

define Build/Compile
	[ -n "$(SC_KERNEL_COHORT)" ] && [ -s "$(SC_KERNEL_COHORT)/kernel.notes" ] || \
		{ echo "kernel-identity: cohort kernel.notes missing"; exit 1; }
	sha256sum "$(SC_KERNEL_COHORT)/kernel.notes" | cut -d' ' -f1 > $(PKG_BUILD_DIR)/notes.sha256
endef

define Package/kernel-identity/install
	$(INSTALL_DIR) $(1)/lib/preinit $(1)/lib/kernel-identity
	$(INSTALL_DATA) ./files/lib/preinit/05_kernel_identity $(1)/lib/preinit/
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/notes.sha256 $(1)/lib/kernel-identity/
endef

$(eval $(call BuildPackage,kernel-identity))
