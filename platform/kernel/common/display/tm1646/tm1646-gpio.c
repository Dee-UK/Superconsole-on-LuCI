// SPDX-License-Identifier: GPL-2.0-only
/* Native serial segment display; glyphs/scrolling and brightness use Linux classes. */
#include <linux/delay.h>
#include <linux/err.h>
#include <linux/gpio/consumer.h>
#include <linux/leds.h>
#include <linux/module.h>
#include <linux/mod_devicetable.h>
#include <linux/platform_device.h>
#include <linux/property.h>
#include <linux/spinlock.h>
#include <linux/sched.h>
#include <linux/slab.h>
#include <linux/workqueue.h>

#include "line-display.h"
#include "tm1646-protocol.h"

struct tm1646 {
	struct linedisp linedisp;
	struct led_classdev brightness_led;
	struct gpio_desc *data;
	struct gpio_desc *clock;
	struct work_struct work;
	spinlock_t lock;
	struct device *dev;
	struct tm1646_bus bus;
	u8 mapping[TM1646_MAX_DIGITS * TM1646_SEGMENTS];
	u8 segments[TM1646_MAX_DIGITS];
	unsigned int digits;
	unsigned int brightness;
	u64 generation;
	bool stopping;
};

static int tm1646_data(void *ctx, bool high)
{
	struct tm1646 *display = ctx;

	gpiod_set_value_cansleep(display->data, high);
	return 0;
}

static int tm1646_clock(void *ctx, bool high)
{
	struct tm1646 *display = ctx;

	gpiod_set_value_cansleep(display->clock, high);
	return 0;
}

static void tm1646_delay(void *ctx)
{
	(void)ctx;
	/* Worker context permits GPIO expanders and sleeping delays. */
	usleep_range(2, 5);
}

static void tm1646_update_work(struct work_struct *work)
{
	struct tm1646 *display = container_of(work, struct tm1646, work);
	u8 segments[TM1646_MAX_DIGITS], frame[TM1646_RAM_BYTES];
	unsigned int brightness;
	unsigned long flags;
	u64 generation;
	int ret;
	bool again;

	for (;;) {
		spin_lock_irqsave(&display->lock, flags);
		if (display->stopping) {
			spin_unlock_irqrestore(&display->lock, flags);
			return;
		}
		memcpy(segments, display->segments, sizeof(segments));
		brightness = display->brightness;
		generation = display->generation;
		spin_unlock_irqrestore(&display->lock, flags);

		ret = tm1646_encode(segments, display->digits, display->mapping, frame);
		if (!ret)
			ret = tm1646_write(&display->bus, frame, brightness);
		if (ret)
			dev_err_ratelimited(display->dev, "display transfer failed: %d\n", ret);

		spin_lock_irqsave(&display->lock, flags);
		again = !display->stopping && display->generation != generation;
		spin_unlock_irqrestore(&display->lock, flags);
		if (!again)
			return;
		cond_resched();
	}
}

static int tm1646_map_type(struct linedisp *linedisp)
{
	(void)linedisp;
	return LINEDISP_MAP_SEG7;
}

static void tm1646_message_update(struct linedisp *linedisp)
{
	struct tm1646 *display = container_of(linedisp, struct tm1646, linedisp);
	unsigned long flags;
	unsigned int i;
	int glyph;

	/* linedisp can call from its scroll timer. Snapshot here; never sleep or
	 * leave the worker holding pointers to framework-owned message/map buffers.
	 */
	spin_lock_irqsave(&display->lock, flags);
	if (!display->stopping) {
		for (i = 0; i < display->digits; i++) {
			glyph = map_to_seg7(&linedisp->map->map.seg7, (u8)linedisp->buf[i]);
			display->segments[i] = glyph < 0 ? 0 : glyph & 0x7f;
		}
		display->generation++;
		queue_work(system_long_wq, &display->work);
	}
	spin_unlock_irqrestore(&display->lock, flags);
}

static const struct linedisp_ops tm1646_linedisp_ops = {
	.get_map_type = tm1646_map_type,
	.update = tm1646_message_update,
};

static void tm1646_brightness_set(struct led_classdev *led, enum led_brightness brightness)
{
	struct tm1646 *display = container_of(led, struct tm1646, brightness_led);
	unsigned long flags;

	spin_lock_irqsave(&display->lock, flags);
	if (!display->stopping && (unsigned int)brightness <= TM1646_BRIGHTNESS_MAX) {
		display->brightness = brightness;
		display->generation++;
		queue_work(system_long_wq, &display->work);
	}
	spin_unlock_irqrestore(&display->lock, flags);
}

static void tm1646_begin_stop(struct tm1646 *display)
{
	unsigned long flags;

	spin_lock_irqsave(&display->lock, flags);
	display->stopping = true;
	spin_unlock_irqrestore(&display->lock, flags);
}

static void tm1646_stop(void *data)
{
	struct tm1646 *display = data;
	u8 blank[TM1646_RAM_BYTES] = {};

	tm1646_begin_stop(display);
	cancel_work_sync(&display->work);
	tm1646_write(&display->bus, blank, 0);
}

static void tm1646_linedisp_release(void *data)
{
	struct tm1646 *display = data;

	/* Gate all producers before freeing linedisp map/message storage. Managed
	 * LED cleanup follows this action; the final stop action drains work and
	 * blanks while GPIO descriptors and private storage are still owned.
	 */
	tm1646_begin_stop(display);
	linedisp_unregister(&display->linedisp);
}

static int tm1646_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct led_init_data led_init = {};
	struct tm1646 *display;
	u32 brightness = 5;
	int count, ret;

	display = devm_kzalloc(dev, sizeof(*display), GFP_KERNEL);
	if (!display)
		return -ENOMEM;
	display->dev = dev;
	spin_lock_init(&display->lock);
	INIT_WORK(&display->work, tm1646_update_work);
	count = device_property_count_u8(dev, "titanmec,segment-mapping");
	if (count <= 0 || count > TM1646_MAX_DIGITS * TM1646_SEGMENTS)
		return dev_err_probe(dev, -EINVAL, "invalid segment mapping length\n");
	ret = device_property_read_u8_array(dev, "titanmec,segment-mapping", display->mapping, count);
	if (ret)
		return ret;
	ret = tm1646_validate_map(display->mapping, count);
	if (ret)
		return dev_err_probe(dev, ret, "invalid or duplicate segment mapping\n");
	display->digits = count / TM1646_SEGMENTS;
	if (device_property_present(dev, "default-brightness-level")) {
		ret = device_property_read_u32(dev, "default-brightness-level", &brightness);
		if (ret || brightness > TM1646_BRIGHTNESS_MAX)
			return dev_err_probe(dev, -EINVAL, "invalid default brightness\n");
	}
	display->brightness = brightness;
	display->bus = (struct tm1646_bus) {
		.data = tm1646_data, .clock = tm1646_clock, .delay = tm1646_delay, .ctx = display,
	};
	/* Validate board data before acquiring/direction-setting either output. */
	display->data = devm_gpiod_get(dev, "data", GPIOD_ASIS);
	if (IS_ERR(display->data))
		return dev_err_probe(dev, PTR_ERR(display->data), "data GPIO unavailable\n");
	display->clock = devm_gpiod_get(dev, "clock", GPIOD_ASIS);
	if (IS_ERR(display->clock))
		return dev_err_probe(dev, PTR_ERR(display->clock), "clock GPIO unavailable\n");
	if (display->data == display->clock || gpiod_is_active_low(display->data) ||
	    gpiod_is_active_low(display->clock))
		return dev_err_probe(dev, -EINVAL, "protocol GPIOs must be distinct and active high\n");
	ret = gpiod_direction_output(display->data, 1);
	if (ret)
		return ret;
	ret = gpiod_direction_output(display->clock, 1);
	if (ret)
		return ret;
	ret = devm_add_action_or_reset(dev, tm1646_stop, display);
	if (ret)
		return ret;

	display->brightness_led.max_brightness = TM1646_BRIGHTNESS_MAX;
	display->brightness_led.brightness = brightness;
	display->brightness_led.brightness_set = tm1646_brightness_set;
	led_init.devicename = dev_name(dev);
	led_init.default_label = "display";
	led_init.devname_mandatory = true;
	ret = devm_led_classdev_register_ext(dev, &display->brightness_led, &led_init);
	if (ret)
		return ret;
	ret = linedisp_register(&display->linedisp, dev, display->digits, &tm1646_linedisp_ops);
	if (ret)
		return ret;
	ret = devm_add_action_or_reset(dev, tm1646_linedisp_release, display);
	if (ret)
		return ret;
	platform_set_drvdata(pdev, display);
	return 0;
}

static void tm1646_shutdown(struct platform_device *pdev)
{
	struct tm1646 *display = platform_get_drvdata(pdev);

	tm1646_stop(display);
}

static const struct of_device_id tm1646_of_match[] = {
	{ .compatible = "titanmec,tm1646" },
	{}
};
MODULE_DEVICE_TABLE(of, tm1646_of_match);

static struct platform_driver tm1646_driver = {
	.probe = tm1646_probe,
	.shutdown = tm1646_shutdown,
	.driver = {
		.name = "tm1646-gpio",
		.of_match_table = tm1646_of_match,
	},
};
module_platform_driver(tm1646_driver);
MODULE_DESCRIPTION("TM1646 GPIO serial segment display");
MODULE_LICENSE("GPL");
/* Stable metadata spelling across kernel IMPORT_NS macro argument changes. */
MODULE_INFO(import_ns, "LINEDISP");
