/* Optional, explicit per-unit calibration through the Linux firmware loader. */
static int mt76_get_eeprom_firmware(struct mt76_dev *dev, void *eep, int len)
{
	struct device_node *np = dev->dev->of_node;
	const struct firmware *fw = NULL;
	const char *name;
	int ret;

	if (of_property_present(np, "mediatek,eeprom-data") ||
	    of_property_present(np, "mediatek,mtd-eeprom") ||
	    of_property_match_string(np, "nvmem-cell-names", "eeprom") >= 0)
		return -EINVAL;
	if (of_property_count_strings(np, "mediatek,eeprom-firmware") != 1)
		return -EINVAL;
	ret = of_property_read_string(np, "mediatek,eeprom-firmware", &name);
	if (ret)
		return ret;
	/* Relative firmware names only; never accept an arbitrary filesystem path. */
	if (!*name || *name == '/' || strlen(name) > 255 ||
	    strstr(name, "..") || strstr(name, "//") || strchr(name, '\\'))
		return -EINVAL;
	ret = request_firmware(&fw, name, dev->dev);
	if (ret)
		return ret;
	if (!fw || !fw->data || len <= 0 || fw->size != (size_t)len) {
		ret = -EINVAL;
		goto out;
	}
	memcpy(eep, fw->data, len);
out:
	release_firmware(fw);
	return ret;
}
