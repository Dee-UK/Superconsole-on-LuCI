# Cohort kernel modules are packaged byte-identical (owner rule, ADR-0015: no change to
# supplied modules). OpenWrt's package step strips every relocatable ELF it packages
# (scripts/strip-kmod.sh via RSTRIP), which would alter the cohort's modules. This file is
# included only by a cohort target's modules.mk, i.e. only into package/kernel/linux,
# which builds kmods only; userspace binaries elsewhere are stripped as usual. The image
# manifest checks every installed module against the cohort's hashes.
#
# Included from prebuilt-kernel.mk, which the target Makefile pulls in while OpenWrt
# parses package/kernel/linux (via kernel.mk and target.mk), before the upstream module
# definitions in package/kernel/linux/modules/*.mk generate their package rules.
ifneq ($(filter %/package/kernel/linux,$(CURDIR)),)
  RSTRIP:=:
endif
