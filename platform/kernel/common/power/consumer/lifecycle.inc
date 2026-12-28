static int bring_up_probe(struct platform_device *pdev)
{
	int ret;

	if (!pdev->dev.pm_domain)
		return -EPROBE_DEFER;

	pm_runtime_enable(&pdev->dev);
	ret = pm_runtime_resume_and_get(&pdev->dev);
	if (ret < 0) {
		pm_runtime_disable(&pdev->dev);
		return ret;
	}

	/* Keep the declared native domain available until this consumer detaches. */
	return 0;
}

static void bring_up_remove(struct platform_device *pdev)
{
	int ret = pm_runtime_put_sync(&pdev->dev);

	if (ret < 0)
		dev_warn(&pdev->dev, "power-domain release failed: %d\n", ret);
	pm_runtime_disable(&pdev->dev);
}
