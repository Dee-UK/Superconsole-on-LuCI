# Single common subtarget. OpenWrt's image layer selects devices as
# CONFIG_TARGET_<board>_<subtarget>_DEVICE_<device>, so a target needs a subtarget for
# its device images to build (without one the device is silently treated as unselected).
BOARDNAME:=Generic

define Target/Description
	MT6990 boards (common SuperConsole subtarget).
endef
