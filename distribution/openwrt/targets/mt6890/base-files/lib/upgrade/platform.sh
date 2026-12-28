# MT6890 family: sysupgrade is not supported until each board's A/B writer and
# image contract (devices/<id>/image.toml) are qualified. Refuse every image so
# that nothing is written to flash by accident. A board with a writer replaces these
# functions from its own later-sorting file (devices/e5-250ma: rootfs_a.sh).
platform_check_image() {
	echo "sysupgrade is not supported on this board in this release"
	return 1
}

platform_do_upgrade() {
	return 1
}
