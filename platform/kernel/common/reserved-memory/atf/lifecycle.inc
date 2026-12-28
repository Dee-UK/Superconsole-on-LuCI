/* SPDX-License-Identifier: GPL-2.0-only */
/* Caller holds atf_state_mutex. Never hold the data mutex during proc rundown. */
static void atf_logger_cleanup(void)
{
	mutex_lock(&atf_mutex);
	WRITE_ONCE(atf_online, false);
	mutex_unlock(&atf_mutex);
	wake_up_interruptible(&atf_log_wq);
	proc_remove(atf_proc_dir);
	atf_proc_dir = NULL;
	if (atf_raw_registered)
		misc_deregister(&atf_raw_buf_dev);
	if (atf_log_registered)
		misc_deregister(&atf_log_dev);
	atf_log_registered = atf_raw_registered = false;
	mutex_lock(&atf_mutex);
	if (atf_buf_vir_addr)
		iounmap(atf_buf_vir_addr);
	atf_buf_vir_addr = NULL;
	atf_buf_vir_ctrl = NULL;
	atf_log_vir_addr = NULL;
	atf_buf_phy_ctrl = atf_buf_len = atf_log_len = atf_raw_read_offset = 0;
	mutex_unlock(&atf_mutex);
}

static int atf_logger_probe(struct platform_device *pdev)
{
	int ret;
	u64 ring_size;

	mutex_lock(&atf_state_mutex);
	if (atf_buf_vir_addr) {
		ret = -EBUSY;
		goto out;
	}
	ret = dt_parse_atf_logger_buf();
	if (ret)
		goto fail;
	atf_buf_vir_addr = ioremap_wc(atf_buf_phy_ctrl, atf_buf_len);
	if (!atf_buf_vir_addr) {
		ret = -ENOMEM;
		goto fail;
	}
	atf_buf_vir_ctrl = (union atf_log_ctrl_t *)atf_buf_vir_addr;
	ring_size = READ_ONCE(atf_buf_vir_ctrl->info.atf_log_size);
	ret = atf_validate_ring(atf_buf_len, ring_size);
	if (ret)
		goto fail;
	atf_log_len = ring_size;
	atf_log_vir_addr = atf_buf_vir_addr + ATF_LOG_CTRL_BUF_SIZE;
	/* Preserve the existing secure firmware time-sync service. */
	atf_time_sync_resume(NULL);
	/* Endpoints reject opens until the complete publication succeeds. */
	ret = misc_register(&atf_log_dev);
	if (ret)
		goto fail;
	atf_log_registered = true;
	ret = misc_register(&atf_raw_buf_dev);
	if (ret)
		goto fail;
	atf_raw_registered = true;
	atf_proc_dir = proc_mkdir("atf_log", NULL);
	if (!atf_proc_dir || !proc_create("atf_log", 0440, atf_proc_dir, &atf_log_proc_ops) ||
	    !proc_create("atf_raw_buf", 0440, atf_proc_dir, &atf_raw_buf_proc_ops)) {
		ret = -ENOMEM;
		goto fail;
	}
	mutex_lock(&atf_mutex);
	if (!++atf_generation)
		++atf_generation;
	WRITE_ONCE(atf_online, true);
	mutex_unlock(&atf_mutex);
	ret = 0;
	goto out;
fail:
	atf_logger_cleanup();
out:
	mutex_unlock(&atf_state_mutex);
	return ret;
}

static void atf_logger_remove(struct platform_device *pdev)
{
	mutex_lock(&atf_state_mutex);
	atf_logger_cleanup();
	mutex_unlock(&atf_state_mutex);
}
