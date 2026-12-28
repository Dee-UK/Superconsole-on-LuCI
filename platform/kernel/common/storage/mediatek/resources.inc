/* Native regulator vote from the declared DT supply; no board-name or unit data. */
static void msdc_release_vcore(void *data)
{
	int ret = regulator_set_voltage(data, 0, INT_MAX);

	if (ret)
		pr_warn("mtk-sd: core voltage request release failed: %d\n", ret);
}

static int msdc_request_vcore(struct device *dev)
{
	struct regulator *vcore;
	u32 required;
	int ret;
	bool request = of_property_present(dev->of_node, "req-vcore");
	bool supply = of_property_present(dev->of_node, "dvfsrc-vcore-supply");

	if (!request && !supply)
		return 0;
	if (!request || !supply)
		return -EINVAL;
	ret = of_property_read_u32(dev->of_node, "req-vcore", &required);
	if (ret)
		return ret;
	if (!required || required > INT_MAX)
		return -ERANGE;
	vcore = devm_regulator_get(dev, "dvfsrc-vcore");
	if (IS_ERR(vcore))
		return dev_err_probe(dev, PTR_ERR(vcore), "Core voltage provider unavailable\n");
	ret = regulator_set_voltage(vcore, required, INT_MAX);
	if (ret)
		return dev_err_probe(dev, ret, "Core voltage request failed\n");
	/* Registered before clock acquisition: normal driver stop precedes devres. */
	return devm_add_action_or_reset(dev, msdc_release_vcore, vcore);
}

static int msdc_map_top(struct platform_device *pdev, struct msdc_host *host)
{
	struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, 1);

	if (!res)
		return host->dev_comp->needs_top_base ? -EINVAL : 0;
	host->top_base = devm_ioremap_resource(&pdev->dev, res);
	if (IS_ERR(host->top_base))
		return PTR_ERR(host->top_base);
	return 0;
}
