# KernelPackage for a cohort's own gpio-button-hotplug module (ADR-0015): OpenWrt's
# package/kernel/gpio-button-hotplug is out of tree and is not built for cohort targets.
# Events feed OpenWrt's standard button hotplug (/etc/rc.button). Target sets
# SC_INTREE_WIRELESS_TARGET (shared target guard).
define KernelPackage/intree-gpio-button-hotplug
  SUBMENU:=Input modules (kernel cohort)
  TITLE:=gpio-button-hotplug from the kernel cohort
  DEPENDS:=@$(SC_INTREE_WIRELESS_TARGET)
  FILES:=$(LINUX_DIR)/drivers/input/keyboard/gpio-button-hotplug.ko
  AUTOLOAD:=$(call AutoProbe,gpio-button-hotplug,1)
endef
$(eval $(call KernelPackage,intree-gpio-button-hotplug))
