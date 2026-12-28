/* Native MT6890 startup is independent of optional diagnostic facilities.
 * This replaces the inherited, unconditional RAM-trial deferral. */
enum mt6890_lpm_stage {
	MT6890_LPM_FS, MT6890_LPM_CPUPM, MT6890_LPM_COMMON_FS,
	MT6890_LPM_GS, MT6890_LPM_PM, MT6890_LPM_TRACE, MT6890_LPM_LOGGER,
};
static unsigned long mt6890_lpm_stages;

static void mt6890_lpm_cleanup(void)
{
	if (test_and_clear_bit(MT6890_LPM_LOGGER, &mt6890_lpm_stages))
		lpm_logger_deinit();
	if (test_and_clear_bit(MT6890_LPM_TRACE, &mt6890_lpm_stages))
		mt6890_lpm_trace_deinit();
	if (test_and_clear_bit(MT6890_LPM_PM, &mt6890_lpm_stages))
		lpm_dbg_pm_exit();
#if IS_ENABLED(CONFIG_MTK_LPM_GS_DUMP_SUPPORT)
	if (test_and_clear_bit(MT6890_LPM_GS, &mt6890_lpm_stages))
		mt6890_power_gs_deinit();
#endif
	if (test_and_clear_bit(MT6890_LPM_COMMON_FS, &mt6890_lpm_stages))
		lpm_dbg_common_fs_exit();
	if (test_and_clear_bit(MT6890_LPM_CPUPM, &mt6890_lpm_stages))
		mtk_cpupm_dbg_exit();
	if (test_and_clear_bit(MT6890_LPM_FS, &mt6890_lpm_stages))
		mt6890_dbg_fs_exit();
}

static int __init mt6890_dbg_late_initcall(void)
{
	int ret;

	if (!IS_ENABLED(CONFIG_MTK_BSP_DIAGNOSTICS) ||
	    !test_bit(MT6890_LPM_PM, &mt6890_lpm_stages))
		return 0;
	ret = mt6890_lpm_trace_init();
	if (ret)
		return ret;
	__set_bit(MT6890_LPM_TRACE, &mt6890_lpm_stages);
	ret = lpm_logger_init();
	if (ret) {
		test_and_clear_bit(MT6890_LPM_TRACE, &mt6890_lpm_stages);
		mt6890_lpm_trace_deinit();
		return ret;
	}
	__set_bit(MT6890_LPM_LOGGER, &mt6890_lpm_stages);
	return 0;
}
#ifndef MTK_LPM_MODE_MODULE
late_initcall_sync(mt6890_dbg_late_initcall);
#endif

int __init mt6890_dbg_init(void)
{
	int ret;

	if (IS_ENABLED(CONFIG_MTK_LPM_DEVELOPMENT_DEFER)) {
		pr_warn("MT6890: development-only LPM initialization deferral selected\n");
		return 0;
	}
	/* Includes native SPM resource-constraint setup and CPU-idle interfaces. */
	ret = mt6890_dbg_fs_init();
	if (ret)
		return ret;
	__set_bit(MT6890_LPM_FS, &mt6890_lpm_stages);
	/* Native CPU-PM mappings, QoS ownership and CPC time synchronization. */
	ret = mtk_cpupm_dbg_init();
	if (ret)
		goto fail;
	__set_bit(MT6890_LPM_CPUPM, &mt6890_lpm_stages);
	if (IS_ENABLED(CONFIG_MTK_BSP_DIAGNOSTICS)) {
		ret = lpm_dbg_common_fs_init();
		if (ret)
			goto fail;
		__set_bit(MT6890_LPM_COMMON_FS, &mt6890_lpm_stages);
#if IS_ENABLED(CONFIG_MTK_LPM_GS_DUMP_SUPPORT)
		ret = mt6890_power_gs_init();
		if (ret)
			goto fail;
		__set_bit(MT6890_LPM_GS, &mt6890_lpm_stages);
#endif
		ret = lpm_dbg_pm_init();
		if (ret)
			goto fail;
		__set_bit(MT6890_LPM_PM, &mt6890_lpm_stages);
	}
#ifdef MTK_LPM_MODE_MODULE
	ret = mt6890_dbg_late_initcall();
	if (ret)
		goto fail;
#endif
	return 0;
fail:
	mt6890_lpm_cleanup();
	return ret;
}

void __exit mt6890_dbg_exit(void)
{
	mt6890_lpm_cleanup();
}
