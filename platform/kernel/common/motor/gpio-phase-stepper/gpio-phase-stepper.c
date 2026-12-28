// SPDX-License-Identifier: GPL-2.0-only
/* Bounded relative motion for a four-input, externally driven GPIO stepper.
 * No signal search, homing, angle estimation or board policy belongs here.
 */
#include <linux/atomic.h>
#include <linux/compat.h>
#include <linux/gpio/consumer.h>
#include <linux/kref.h>
#include <linux/ktime.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm.h>
#include <linux/property.h>
#include <linux/sched/signal.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/wait.h>
#include "sequence.h"

struct gpio_stepper {
	struct miscdevice misc;
	struct kref refs;
	struct mutex motion;
	struct gpio_descs *gpios;
	struct sc_stepper_info limits;
	wait_queue_head_t wait;
	atomic_t opened, stop, running, completed;
	bool present, suspended;
	unsigned int phase;
};

static int stepper_output(struct gpio_stepper *s, unsigned long mask)
{
	return gpiod_set_array_value_cansleep(4, s->gpios->desc,
					    s->gpios->info, &mask);
}

static void stepper_free(struct kref *ref)
{
	struct gpio_stepper *s = container_of(ref, struct gpio_stepper, refs);

	kfree(s->misc.name);
	kfree(s);
}

static void stepper_stop(struct gpio_stepper *s)
{
	atomic_set(&s->stop, 1);
	wake_up_interruptible(&s->wait);
}

static int stepper_open(struct inode *inode, struct file *file)
{
	struct gpio_stepper *s = container_of(file->private_data,
						    struct gpio_stepper, misc);

	if (atomic_cmpxchg(&s->opened, 0, 1))
		return -EBUSY;
	/* misc core serializes open against misc_deregister. The kref keeps
	 * file state alive after unbind; GPIOs are never used after removal.
	 */
	kref_get(&s->refs);
	file->private_data = s;
	return nonseekable_open(inode, file);
}

static int stepper_release(struct inode *inode, struct file *file)
{
	struct gpio_stepper *s = file->private_data;
	int ret;

	stepper_stop(s);
	mutex_lock(&s->motion);
	if (READ_ONCE(s->present)) {
		ret = stepper_output(s, 0);
		if (ret)
			dev_err(s->misc.parent, "cannot deenergize motor phases: %d\n", ret);
	}
	mutex_unlock(&s->motion);
	atomic_set(&s->opened, 0);
	kref_put(&s->refs, stepper_free);
	return 0;
}

static long stepper_move(struct gpio_stepper *s, const struct sc_stepper_move *m)
{
	unsigned int count, i;
	ktime_t deadline;
	int ret = 0, off_ret;

	if (!sc_stepper_request_valid(m, &s->limits))
		return -EINVAL;
	/* Do not queue a second motion behind the first on a shared fd. */
	if (!mutex_trylock(&s->motion))
		return -EBUSY;
	atomic_set(&s->stop, 0);
	if (!READ_ONCE(s->present)) {
		ret = -ENODEV;
		goto unlock;
	}
	if (READ_ONCE(s->suspended)) {
		ret = -EHOSTDOWN;
		goto unlock;
	}
	count = m->steps < 0 ? -(__s64)m->steps : m->steps;
	deadline = ktime_add_ms(ktime_get(), s->limits.max_duration_ms);
	atomic_set(&s->completed, 0);
	atomic_set(&s->running, 1);
	for (i = 0; i < count; i++) {
		ktime_t dwell, remaining;

		if (atomic_read(&s->stop)) {
			ret = -ECANCELED;
			break;
		}
		if (signal_pending(current)) {
			ret = -EINTR;
			break;
		}
		if (ktime_compare(ktime_get(), deadline) >= 0) {
			ret = -ETIMEDOUT;
			break;
		}
		s->phase = sc_stepper_phase(s->phase, m->steps < 0);
		ret = stepper_output(s, sc_stepper_mask(s->phase));
		if (ret)
			break;
		atomic_set(&s->completed, m->steps < 0 ? -(int)(i + 1) : (int)(i + 1));
		remaining = ktime_sub(deadline, ktime_get());
		if (ktime_to_ns(remaining) <= 0) {
			ret = -ETIMEDOUT;
			break;
		}
		dwell = ns_to_ktime((u64)m->interval_us * 1000);
		if (ktime_compare(dwell, remaining) > 0)
			dwell = remaining;
		ret = wait_event_interruptible_hrtimeout(s->wait,
			atomic_read(&s->stop), dwell);
		if (ret == -ETIME) {
			if (ktime_compare(ktime_get(), deadline) >= 0) {
				ret = -ETIMEDOUT;
				break;
			}
			ret = 0; /* The requested phase dwell elapsed. */
		}
		else if (ret) {
			ret = -EINTR; /* Never automatically restart a partial move. */
			break;
		} else {
			ret = -ECANCELED;
			break;
		}
	}
	/* Normal completion also releases the coils; no indefinite holding. */
	off_ret = stepper_output(s, 0);
	if (off_ret) {
		dev_err(s->misc.parent, "cannot deenergize motor phases: %d\n", off_ret);
		ret = off_ret;
	}
	atomic_set(&s->running, 0);
unlock:
	mutex_unlock(&s->motion);
	return ret;
}

static long stepper_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct gpio_stepper *s = file->private_data;
	struct sc_stepper_move move;
	struct sc_stepper_info info;

	switch (cmd) {
	case SC_STEPPER_MOVE:
		if (copy_from_user(&move, (void __user *)arg, sizeof(move)))
			return -EFAULT;
		return stepper_move(s, &move);
	case SC_STEPPER_STOP:
		stepper_stop(s);
		return 0;
	case SC_STEPPER_GET_INFO:
		if (!READ_ONCE(s->present))
			return -ENODEV;
		info = s->limits;
		info.running = atomic_read(&s->running);
		info.completed_steps = atomic_read(&s->completed);
		return copy_to_user((void __user *)arg, &info, sizeof(info)) ? -EFAULT : 0;
	default:
		return -ENOTTY;
	}
}

static const struct file_operations stepper_fops = {
	.owner = THIS_MODULE,
	.open = stepper_open,
	.release = stepper_release,
	.unlocked_ioctl = stepper_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = compat_ptr_ioctl,
#endif
};

static int stepper_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gpio_stepper *s;
	int ret;

	s = kzalloc(sizeof(*s), GFP_KERNEL);
	if (!s)
		return -ENOMEM;
	kref_init(&s->refs);
	mutex_init(&s->motion);
	init_waitqueue_head(&s->wait);
	s->phase = 7;
	s->limits.version = SC_STEPPER_API_VERSION;
	ret = device_property_read_u32(dev, "max-steps", &s->limits.max_steps);
	ret |= device_property_read_u32(dev, "min-step-interval-us", &s->limits.min_interval_us);
	ret |= device_property_read_u32(dev, "max-step-interval-us", &s->limits.max_interval_us);
	ret |= device_property_read_u32(dev, "max-motion-duration-ms", &s->limits.max_duration_ms);
	if (ret || !sc_stepper_limits_valid(&s->limits)) {
		ret = dev_err_probe(dev, -EINVAL, "missing or invalid relative-motion limits\n");
		goto put;
	}
	s->gpios = devm_gpiod_get_array(dev, "phase", GPIOD_OUT_LOW);
	if (IS_ERR(s->gpios)) {
		ret = dev_err_probe(dev, PTR_ERR(s->gpios), "phase GPIO acquisition failed\n");
		goto put;
	}
	if (s->gpios->ndescs != 4) {
		ret = dev_err_probe(dev, -EINVAL, "exactly four phase GPIOs required\n");
		goto put;
	}
	s->misc.name = kasprintf(GFP_KERNEL, "gpio-stepper-%s", dev_name(dev));
	if (!s->misc.name) {
		ret = -ENOMEM;
		goto put;
	}
	s->misc.minor = MISC_DYNAMIC_MINOR;
	s->misc.fops = &stepper_fops;
	s->misc.parent = dev;
	s->misc.mode = 0600;
	s->present = true;
	platform_set_drvdata(pdev, s);
	ret = misc_register(&s->misc);
	if (ret)
		goto put;
	return 0;
put:
	kref_put(&s->refs, stepper_free);
	return ret;
}

static int stepper_quiesce(struct gpio_stepper *s)
{
	int ret;

	stepper_stop(s);
	mutex_lock(&s->motion);
	/* GPIO provider failures remain visible. */
	ret = stepper_output(s, 0);
	if (ret)
		dev_err(s->misc.parent, "cannot deenergize motor phases: %d\n", ret);
	mutex_unlock(&s->motion);
	return ret;
}

static void stepper_remove(struct platform_device *pdev)
{
	struct gpio_stepper *s = platform_get_drvdata(pdev);

	WRITE_ONCE(s->present, false);
	misc_deregister(&s->misc);
	stepper_quiesce(s);
	kref_put(&s->refs, stepper_free);
}

static void stepper_shutdown(struct platform_device *pdev)
{
	struct gpio_stepper *s = platform_get_drvdata(pdev);

	WRITE_ONCE(s->suspended, true);
	stepper_quiesce(s);
}

static int stepper_suspend(struct device *dev)
{
	struct gpio_stepper *s = dev_get_drvdata(dev);
	int ret;

	WRITE_ONCE(s->suspended, true);
	ret = stepper_quiesce(s);
	if (ret)
		WRITE_ONCE(s->suspended, false);
	return ret;
}

static int stepper_resume(struct device *dev)
{
	struct gpio_stepper *s = dev_get_drvdata(dev);

	WRITE_ONCE(s->suspended, false);
	return 0;
}

static DEFINE_SIMPLE_DEV_PM_OPS(stepper_pm, stepper_suspend, stepper_resume);
static const struct of_device_id stepper_of_match[] = {
	{ .compatible = "superconsole,gpio-phase-stepper" },
	{ }
};
MODULE_DEVICE_TABLE(of, stepper_of_match);

static struct platform_driver stepper_driver = {
	.probe = stepper_probe,
	.remove = stepper_remove,
	.shutdown = stepper_shutdown,
	.driver = {
		.name = "gpio-phase-stepper",
		.of_match_table = stepper_of_match,
		.pm = pm_sleep_ptr(&stepper_pm),
	},
};
module_platform_driver(stepper_driver);
MODULE_DESCRIPTION("Bounded four-phase GPIO stepper motor");
MODULE_AUTHOR("SuperConsole contributors");
MODULE_LICENSE("GPL");
