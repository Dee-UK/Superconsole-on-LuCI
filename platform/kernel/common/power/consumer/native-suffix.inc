
static const struct of_device_id mtk_genpd_consumer_of_ids[] = {
	{ .compatible = "mediatek,scpsys-bring-up" },
	{ .compatible = "mediatek,scpsys-bringup-mt6779" },
	{ }
};
MODULE_DEVICE_TABLE(of, mtk_genpd_consumer_of_ids);

static struct platform_driver mtk_genpd_consumer_driver = {
	.probe = bring_up_probe,
	.remove = bring_up_remove,
	.driver = {
		.name = "mtk-genpd-consumer",
		.of_match_table = mtk_genpd_consumer_of_ids,
	},
};
builtin_platform_driver(mtk_genpd_consumer_driver);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Native MediaTek explicit power-domain lifetime consumer");
