# Common prebuilt-kernel stage for every SuperConsole SoC-family target (ADR-0015).
# Staged into the tree as target/linux/superconsole-common (no Makefile, so OpenWrt
# does not list it as a target). A target includes it after target.mk.
#
# It replaces OpenWrt's kernel prepare, configure and compile steps with staging of one
# admitted SC-KERNEL cohort. Nothing is compiled, and no kernel configuration, module or
# module metadata is changed. OpenWrt's KernelPackage rules then package the cohort's
# own modules from LINUX_DIR. LINUX_VERMAGIC is OpenWrt's package-identity hash,
# computed by OpenWrt's own algorithm (kernel-defaults.mk) from the cohort's exact
# config. The kernel ABI identity (module vermagic, Module.symvers) is the cohort's and
# is verified on admission, never set here.
SC_KERNEL_COHORT ?=
# Modules stage under the full admitted LINUX_UNAME_VERSION, separately from APK/source version.
include $(TOPDIR)/target/linux/superconsole-common/cohort-kmod-packaging.mk
LINUX_SITE:=

define Kernel/Prepare
	$(if $(filter $(LINUX_VERSION) $(LINUX_VERSION)-% $(LINUX_VERSION)+%,$(LINUX_UNAME_VERSION)),,\
	  $(error Cohort release $(LINUX_UNAME_VERSION) incompatible with OpenWrt $(LINUX_VERSION)))
	$(TOPDIR)/target/linux/superconsole-common/stage-cohort.sh "$(SC_KERNEL_COHORT)" "$(LINUX_DIR)" "$(LINUX_UNAME_VERSION)" "$(LINUX_KARCH)"
endef

define Kernel/Configure
	cp $(LINUX_DIR)/.config $(LINUX_DIR)/.config.set
	grep '=[ym]' $(LINUX_DIR)/.config.set | LC_ALL=C sort | $(MKHASH) md5 > $(LINUX_DIR)/.vermagic
endef

define Kernel/CompileModules
	cmp $(SC_KERNEL_COHORT)/kernel.config $(LINUX_DIR)/.config
endef

define Kernel/CompileImage
	$(CP) $(LINUX_DIR)/arch/$(LINUX_KARCH)/boot/Image $(KERNEL_BUILD_DIR)/Image
	$(CP) $(LINUX_DIR)/arch/$(LINUX_KARCH)/boot/Image.gz $(KERNEL_BUILD_DIR)/Image.gz
endef

define Kernel/CompileImage/Initramfs
endef
