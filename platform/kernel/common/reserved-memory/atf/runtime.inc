/* SPDX-License-Identifier: GPL-2.0-only */
/* Lifecycle operations serialize independently of file operations/proc rundown. */
static DEFINE_MUTEX(atf_state_mutex);
static bool atf_online;
static unsigned long atf_generation;
static struct proc_dir_entry *atf_proc_dir;
static bool atf_log_registered, atf_raw_registered;

/* Caller holds atf_mutex, including every shared-memory dereference. */
static bool atf_live(struct file *file)
{
	return atf_online && (unsigned long)file->private_data == atf_generation;
}

static int dt_parse_atf_logger_buf(void)
{
	struct device_node *node;
	struct reserved_mem *rmem;

	node = of_find_compatible_node(NULL, NULL, "mediatek,atf-log-reserved");
	if (!node)
		return -ENODEV;
	rmem = of_reserved_mem_lookup(node);
	of_node_put(node);
	if (!rmem || atf_validate_region(rmem->base, rmem->size))
		return -EINVAL;
	atf_buf_phy_ctrl = rmem->base;
	atf_buf_len = rmem->size;
	return 0;
}

static ssize_t do_read_log_to_usr(char __user *buf, size_t count)
{
	u32 write = READ_ONCE(atf_buf_vir_ctrl->info.atf_write_offset);
	u32 read = READ_ONCE(atf_buf_vir_ctrl->info.atf_read_offset);
	size_t available, right;

	if (!atf_valid_indices(write, read, atf_log_len))
		return -EIO;
	/* Subtraction by branch avoids overflow of write + length. */
	available = write >= read ? write - read : atf_log_len - read + write;
	count = min(count, available);
	if (!count)
		return 0;
	right = min(count, (size_t)atf_log_len - read);
	if (copy_to_user(buf, atf_log_vir_addr + read, right) ||
	    (count > right && copy_to_user(buf + right, atf_log_vir_addr, count - right)))
		return -EFAULT;
	/* count <= available <= length - 1; no u32 addition overflow. */
	read = count >= atf_log_len - read ? count - (atf_log_len - read) : read + count;
	WRITE_ONCE(atf_buf_vir_ctrl->info.atf_read_offset, read);
	return count;
}

static int atf_log_open(struct inode *inode, struct file *file)
{
	int ret;

	mutex_lock(&atf_mutex);
	if (!atf_online || !try_module_get(THIS_MODULE)) {
		ret = -ENODEV;
		goto out;
	}
	ret = nonseekable_open(inode, file);
	if (ret)
		module_put(THIS_MODULE);
	else
		file->private_data = (void *)atf_generation;
out:
	mutex_unlock(&atf_mutex);
	return ret;
}

static int atf_log_release(struct inode *ignored, struct file *file)
{
	module_put(THIS_MODULE);
	return 0;
}

static ssize_t atf_log_read(struct file *file, char __user *buf, size_t count, loff_t *pos)
{
	ssize_t ret;
	u32 write, read;

	for (;;) {
		mutex_lock(&atf_mutex);
		if (!atf_live(file)) {
			ret = -ENODEV;
			goto out;
		}
		write = READ_ONCE(atf_buf_vir_ctrl->info.atf_write_offset);
		read = READ_ONCE(atf_buf_vir_ctrl->info.atf_read_offset);
		if (!atf_valid_indices(write, read, atf_log_len)) {
			ret = -EIO;
			goto out;
		}
		if (!count || write != read) {
			ret = do_read_log_to_usr(buf, count);
			if (ret > 0)
				*pos += ret;
			goto out;
		}
		if (file->f_flags & O_NONBLOCK) {
			ret = -EAGAIN;
			goto out;
		}
		mutex_unlock(&atf_mutex);
		/* Firmware has no Linux wakeup. Retain periodic polling, but allow
		 * signals and teardown to drain the reader without retaining a map. */
		ret = wait_event_interruptible_timeout(atf_log_wq, !READ_ONCE(atf_online), HZ);
		if (ret < 0)
			return ret;
	}
out:
	mutex_unlock(&atf_mutex);
	return ret;
}

static unsigned int atf_log_poll(struct file *file, poll_table *wait)
{
	unsigned int ret = 0;
	u32 write, read;

	poll_wait(file, &atf_log_wq, wait);
	mutex_lock(&atf_mutex);
	if (!atf_live(file))
		ret = POLLERR | POLLHUP;
	else if (file->f_mode & FMODE_READ) {
		write = READ_ONCE(atf_buf_vir_ctrl->info.atf_write_offset);
		read = READ_ONCE(atf_buf_vir_ctrl->info.atf_read_offset);
		if (!atf_valid_indices(write, read, atf_log_len))
			ret = POLLERR;
		else if (write != read)
			ret = POLLIN | POLLRDNORM;
	}
	mutex_unlock(&atf_mutex);
	return ret;
}

static ssize_t do_read_raw_buf_to_usr(char __user *buf, size_t count)
{
	if (atf_raw_read_offset > atf_buf_len)
		return -EIO;
	count = min(count, (size_t)atf_buf_len - atf_raw_read_offset);
	if (count && copy_to_user(buf, atf_buf_vir_addr + atf_raw_read_offset, count))
		return -EFAULT;
	atf_raw_read_offset += count;
	return count;
}

static ssize_t atf_raw_buf_read(struct file *file, char __user *buf, size_t count, loff_t *pos)
{
	ssize_t ret;

	mutex_lock(&atf_mutex);
	ret = atf_live(file) ? do_read_raw_buf_to_usr(buf, count) : -ENODEV;
	if (ret > 0)
		*pos += ret;
	mutex_unlock(&atf_mutex);
	return ret;
}

static int atf_raw_buf_open(struct inode *inode, struct file *file)
{
	int ret = atf_log_open(inode, file);

	if (ret)
		return ret;
	mutex_lock(&atf_mutex);
	if (atf_live(file))
		atf_raw_read_offset = 0;
	else
		ret = -ENODEV;
	mutex_unlock(&atf_mutex);
	if (ret)
		module_put(THIS_MODULE);
	return ret;
}

static unsigned int atf_raw_buf_poll(struct file *file, poll_table *wait)
{
	unsigned int ret = 0;

	poll_wait(file, &atf_log_wq, wait);
	mutex_lock(&atf_mutex);
	if (!atf_live(file))
		ret = POLLERR | POLLHUP;
	else if (atf_raw_read_offset > atf_buf_len)
		ret = POLLERR;
	else if ((file->f_mode & FMODE_READ) && atf_raw_read_offset < atf_buf_len)
		ret = POLLIN | POLLRDNORM;
	mutex_unlock(&atf_mutex);
	return ret;
}
