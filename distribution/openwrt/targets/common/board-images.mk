# SPDX-License-Identifier: GPL-2.0-only
# Shared image steps for the LK v2 targets. The distribution selects exactly
# one board and exports the admitted contract. Without it only emit SquashFS.
define Device/Default
  PROFILES := Default
  KERNEL_NAME := Image
  KERNEL := kernel-bin
  FILESYSTEMS := squashfs
  DEVICE_DTS_DIR :=
  IMAGES := rootfs.squashfs
  IMAGE/rootfs.squashfs := append-rootfs
endef

define Build/sc-android-boot-v2
	$(TOPDIR)/target/linux/superconsole-common/android_bootimg_v2.py pack \
		--kernel $(SC_KERNEL_COHORT)/Image.gz --dtb $(SC_KERNEL_COHORT)/$(SC_BOOT_DTIMG) \
		--contract "$(SC_IMAGE_CONTRACT)" --output $@
endef

define Build/sc-ubi-static-rootfs
	$(TOPDIR)/target/linux/superconsole-common/ubi-static-rootfs.sh $(STAGING_DIR_HOST)/bin/ubinize \
		$(IMAGE_ROOTFS) $@ $(SC_UBI_PEB) $(SC_PAGESIZE) $(SC_ROOT_STATIC_ALIGN) $(SC_ROOT_MAX_BYTES) $(SOURCE_DATE_EPOCH) \
		$(SC_ROOT_PART_BYTES) $(SC_UBI_BAD_PEB_RESERVE) $(SC_UBI_INTERNAL_PEBS)
endef

ifeq ($(SC_FIRMWARE_ASSEMBLY),1)
  ifeq ($(SC_ROOT_KIND),nand-ubi)
    SC_ROOT_STEP := sc-ubi-static-rootfs
  else ifeq ($(SC_ROOT_KIND),emmc-gpt)
    SC_ROOT_STEP := append-rootfs | pad-rootfs | check-size $(SC_ROOT_PART_BYTES)
  else
    $(error Unknown root image format)
  endif
  define Device/sc-containers
    IMAGES += $(SC_BOOT_FILE) $(SC_ROOT_FILE)
    IMAGE/$(SC_BOOT_FILE) := sc-android-boot-v2 | check-size $(SC_BOOT_LIMIT)
    IMAGE/$(SC_ROOT_FILE) := $(SC_ROOT_STEP)
  endef
endif
