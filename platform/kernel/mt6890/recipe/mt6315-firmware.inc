// SPDX-License-Identifier: GPL-2.0
/* The two-level MT6890 binding describes firmware-owned rails. Register
 * the original OF nodes for supply lookup, without importing the vendor
 * mode numbers or granting Linux voltage, mode or shutdown control.
 */
static const struct regulator_ops mt6315_monitor_ops = {
	.list_voltage = regulator_list_voltage_linear_range,
	.get_voltage_sel = regulator_get_voltage_sel_regmap,
	.is_enabled = regulator_is_enabled_regmap,
};

static int mt6315_register_monitors(struct spmi_device *pdev, struct regmap *map)
{
	static const struct {
		const char *node;
		unsigned int id, vsel;
	} rails[] = {
		{ "5_vbuck1", MT6315_VBUCK1, MT6315_VBUCK1_DBG0 },
		{ "5_vbuck3", MT6315_VBUCK3, MT6315_VBUCK3_DBG0 },
	};
	struct device *dev = &pdev->dev;
	struct device_node *bank __free(device_node) =
		of_get_child_by_name(dev->of_node, "mt6315_5_regulator");
	unsigned int i;

	if (pdev->usid != 5 || !of_device_is_available(bank) ||
	    !of_device_is_compatible(bank, "mediatek,mt6315_5-regulator"))
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(rails); i++) {
		const struct mt6315_regulator_info *info = &mt6315_regulators[rails[i].id];
		struct device_node *np __free(device_node) =
			of_get_child_by_name(bank, rails[i].node);
		struct regulator_init_data init = {};
		struct regulator_config config = {
			.dev = dev, .regmap = map, .of_node = np, .init_data = &init,
		};
		struct regulator_desc *desc;
		struct regulator_dev *rdev;

		if (!of_device_is_available(np) ||
		    of_property_match_string(np, "regulator-compatible", info->desc.name) < 0 ||
		    !of_property_read_bool(np, "regulator-always-on"))
			return -EINVAL;

		desc = devm_kmemdup(dev, &info->desc, sizeof(*desc), GFP_KERNEL);
		if (!desc)
			return -ENOMEM;

		desc->of_match = NULL; /* Explicit legacy node and read-only constraints. */
		desc->ops = &mt6315_monitor_ops;
		desc->vsel_reg = rails[i].vsel;
		desc->enable_reg = info->status_reg;
		desc->enable_mask = BIT(0);
		init.constraints.name = rails[i].node;
		init.constraints.always_on = true;
		rdev = devm_regulator_register(dev, desc, &config);
		if (IS_ERR(rdev))
			return dev_err_probe(dev, PTR_ERR(rdev), "register %s\n", rails[i].node);
	}

	return 0;
}
