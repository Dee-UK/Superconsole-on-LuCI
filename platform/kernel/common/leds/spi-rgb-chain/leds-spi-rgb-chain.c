// SPDX-License-Identifier: GPL-2.0-only
/* SPI encoded RGB chains, derived from OpenWrt leds-ws2812b:
 * Copyright 2022 Chuanhong Guo <gch981213@gmail.com>
 * Copyright 2026 SuperConsole contributors
 *
 * Native multicolor LED interfaces only. Board DT selects wiring/transport;
 * indication, animation and modem state policy belong to userspace.
 */
#include <linux/led-class-multicolor.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of_device.h>
#include <linux/overflow.h>
#include <linux/property.h>
#include <linux/spi/spi.h>
#include "encoding.h"

#define RGB_CHANNELS 3

struct spi_rgb_transport {
	unsigned int bits, min_hz, max_hz, reset_us;
	bool mode3;
};

static const struct spi_rgb_transport ws2812b = {
	.bits = 3, .min_hz = 2105000, .max_hz = 2850000, .reset_us = 50,
};

/* Names a demonstrated transport, deliberately not an unidentified fitted IC. */
static const struct spi_rgb_transport encoded4 = {
	.bits = 4, .min_hz = 3300000, .max_hz = 3300000, .reset_us = 300, .mode3 = true,
};

struct spi_rgb_priv;
struct spi_rgb_led {
	struct led_classdev_mc mc;
	struct mc_subled subled[RGB_CHANNELS];
	struct spi_rgb_priv *priv;
	struct fwnode_handle *node;
	unsigned int index;
};

struct spi_rgb_priv {
	struct spi_device *spi;
	const struct spi_rgb_transport *transport;
	struct mutex mutex;
	unsigned int count;
	size_t reset_len, data_len;
	u8 *data;
	bool stopped;
	struct spi_rgb_led leds[];
};

static void spi_rgb_byte(struct spi_rgb_priv *priv, size_t index, u8 value)
{
	spi_rgb_encode(priv->data + priv->reset_len + index * priv->transport->bits,
		       value, priv->transport->bits);
}

static int spi_rgb_set(struct led_classdev *cdev, enum led_brightness brightness)
{
	struct spi_rgb_led *led = container_of(lcdev_to_mccdev(cdev), struct spi_rgb_led, mc);
	struct spi_rgb_priv *priv = led->priv;
	unsigned int i;
	int ret;

	mutex_lock(&priv->mutex);
	if (priv->stopped) {
		ret = -ESHUTDOWN;
		goto out;
	}
	led_mc_calc_color_components(&led->mc, brightness);
	for (i = 0; i < RGB_CHANNELS; i++)
		spi_rgb_byte(priv, (size_t)led->index * RGB_CHANNELS + i, led->subled[i].brightness);
	ret = spi_write(priv->spi, priv->data, priv->data_len);
out:
	mutex_unlock(&priv->mutex);
	return ret;
}

static void spi_rgb_put_nodes(void *data)
{
	struct spi_rgb_priv *priv = data;
	unsigned int i;

	for (i = 0; i < priv->count; i++)
		fwnode_handle_put(priv->leds[i].node);
}

static int spi_rgb_probe(struct spi_device *spi)
{
	struct device *dev = &spi->dev;
	const struct spi_rgb_transport *transport = device_get_match_data(dev);
	struct spi_rgb_priv *priv;
	struct fwnode_handle *node;
	unsigned int count = device_get_child_node_count(dev), cur = 0;
	size_t body_len, reset_len, data_len, i;
	bool *used;
	int ret;

	if (!transport || !count || spi->max_speed_hz < transport->min_hz ||
	    spi->max_speed_hz > transport->max_hz || (spi->mode & SPI_LSB_FIRST) ||
	    (spi->bits_per_word && spi->bits_per_word != 8) ||
	    (transport->mode3 && (spi->mode & SPI_MODE_X_MASK) != SPI_MODE_3))
		return dev_err_probe(dev, -EINVAL, "invalid RGB chain transport\n");
	reset_len = DIV_ROUND_UP_ULL((u64)spi->max_speed_hz * transport->reset_us, 8000000);
	if (check_mul_overflow((size_t)count, (size_t)(RGB_CHANNELS * transport->bits), &body_len) ||
	    check_add_overflow(body_len, 2 * reset_len, &data_len) ||
	    data_len > spi_max_transfer_size(spi) || data_len > spi_max_message_size(spi))
		return dev_err_probe(dev, -E2BIG, "RGB frame must fit one continuous SPI transfer\n");
	priv = devm_kzalloc(dev, struct_size(priv, leds, count), GFP_KERNEL);
	if (!priv)
		return -ENOMEM;
	priv->data = devm_kzalloc(dev, data_len, GFP_KERNEL);
	used = devm_kcalloc(dev, count, sizeof(*used), GFP_KERNEL);
	if (!priv->data || !used)
		return -ENOMEM;
	priv->spi = spi;
	priv->transport = transport;
	priv->count = count;
	priv->data_len = data_len;
	priv->reset_len = reset_len;
	ret = devm_mutex_init(dev, &priv->mutex);
	if (ret)
		return ret;
	ret = devm_add_action_or_reset(dev, spi_rgb_put_nodes, priv);
	if (ret)
		return ret;
	for (i = 0; i < (size_t)count * RGB_CHANNELS; i++)
		spi_rgb_byte(priv, i, 0);

	/* Validate and initialise every LED before any registration can call set(). */
	device_for_each_child_node(dev, node) {
		struct spi_rgb_led *led;
		u32 index, colors[RGB_CHANNELS] = {
			LED_COLOR_ID_GREEN, LED_COLOR_ID_RED, LED_COLOR_ID_BLUE,
		};

		ret = fwnode_property_read_u32(node, "reg", &index);
		if (ret || index >= count || cur >= count || used[index]) {
			ret = -EINVAL;
			goto put_node;
		}
		if (fwnode_property_present(node, "color-index")) {
			if (fwnode_property_count_u32(node, "color-index") != RGB_CHANNELS) {
				ret = -EINVAL;
				goto put_node;
			}
			ret = fwnode_property_read_u32_array(node, "color-index", colors, RGB_CHANNELS);
			if (ret)
				goto put_node;
		}
		if ((colors[0] != LED_COLOR_ID_RED && colors[0] != LED_COLOR_ID_GREEN && colors[0] != LED_COLOR_ID_BLUE) ||
		    (colors[1] != LED_COLOR_ID_RED && colors[1] != LED_COLOR_ID_GREEN && colors[1] != LED_COLOR_ID_BLUE) ||
		    (colors[2] != LED_COLOR_ID_RED && colors[2] != LED_COLOR_ID_GREEN && colors[2] != LED_COLOR_ID_BLUE) ||
		    colors[0] == colors[1] || colors[0] == colors[2] || colors[1] == colors[2]) {
			ret = -EINVAL;
			goto put_node;
		}
		used[index] = true;
		led = &priv->leds[cur++];
		led->priv = priv;
		led->index = index;
		led->node = fwnode_handle_get(node);
		led->mc.subled_info = led->subled;
		led->mc.num_colors = RGB_CHANNELS;
		led->mc.led_cdev.max_brightness = 255;
		led->mc.led_cdev.flags = LED_CORE_SUSPENDRESUME;
		led->mc.led_cdev.brightness_set_blocking = spi_rgb_set;
		for (i = 0; i < RGB_CHANNELS; i++) {
			led->subled[i].color_index = colors[i];
			led->subled[i].intensity = 255;
		}
	}
	if (cur != count)
		return -EINVAL;
	spi_set_drvdata(spi, priv);
	spi->bits_per_word = 8;
	ret = spi_setup(spi);
	if (ret)
		return ret;
	ret = spi_write(spi, priv->data, priv->data_len);
	if (ret)
		return dev_err_probe(dev, ret, "initial RGB off frame failed\n");
	for (i = 0; i < count; i++) {
		struct led_init_data init = { .fwnode = priv->leds[i].node };

		if (!fwnode_device_is_available(priv->leds[i].node))
			continue;
		ret = devm_led_classdev_multicolor_register_ext(dev, &priv->leds[i].mc, &init);
		if (ret)
			return ret;
	}
	return 0;
put_node:
	fwnode_handle_put(node);
	return dev_err_probe(dev, ret, "invalid RGB LED declaration\n");
}

static void spi_rgb_stop(struct spi_device *spi)
{
	struct spi_rgb_priv *priv = spi_get_drvdata(spi);
	size_t i;
	int ret;

	mutex_lock(&priv->mutex);
	priv->stopped = true;
	for (i = 0; i < (size_t)priv->count * RGB_CHANNELS; i++)
		spi_rgb_byte(priv, i, 0);
	ret = spi_write(spi, priv->data, priv->data_len);
	mutex_unlock(&priv->mutex);
	if (ret)
		dev_err(&spi->dev, "RGB off frame failed: %d\n", ret);
}

static const struct of_device_id spi_rgb_of_match[] = {
	{ .compatible = "worldsemi,ws2812b", .data = &ws2812b },
	{ .compatible = "superconsole,spi-rgb-chain-4bit", .data = &encoded4 },
	{ }
};
MODULE_DEVICE_TABLE(of, spi_rgb_of_match);

static const struct spi_device_id spi_rgb_ids[] = {
	{ "ws2812b" }, { "spi-rgb-chain-4bit" }, { }
};
MODULE_DEVICE_TABLE(spi, spi_rgb_ids);

static struct spi_driver spi_rgb_driver = {
	.probe = spi_rgb_probe,
	.remove = spi_rgb_stop,
	.shutdown = spi_rgb_stop,
	.id_table = spi_rgb_ids,
	.driver = { .name = "spi-rgb-chain", .of_match_table = spi_rgb_of_match },
};
module_spi_driver(spi_rgb_driver);
MODULE_AUTHOR("Chuanhong Guo; SuperConsole contributors");
MODULE_DESCRIPTION("SPI RGB chains using native multicolor LED class");
MODULE_LICENSE("GPL");
