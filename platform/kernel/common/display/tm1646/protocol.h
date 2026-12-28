/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_TM1646_PROTOCOL_H
#define _SC_TM1646_PROTOCOL_H

#include <linux/errno.h>
#include <linux/string.h>
#include <linux/types.h>

#define TM1646_RAM_BYTES 18
#define TM1646_PACKET_BYTES 16
#define TM1646_MAX_DIGITS 20
#define TM1646_SEGMENTS 7
#define TM1646_BRIGHTNESS_MAX 8

/* Map canonical seg7 a..g bits to controller RAM bits (byte * 8 + bit).
 * Wiring is board data. All 18 RAM addresses are initialized explicitly.
 */
static inline int tm1646_validate_map(const u8 *map, unsigned int count)
{
	u8 used[TM1646_RAM_BYTES] = {};
	unsigned int i;

	if (!map || !count || count > TM1646_MAX_DIGITS * TM1646_SEGMENTS ||
	    count % TM1646_SEGMENTS)
		return -EINVAL;
	for (i = 0; i < count; i++) {
		u8 bit;

		if (map[i] >= TM1646_RAM_BYTES * 8)
			return -ERANGE;
		bit = 1U << (map[i] % 8);
		if (used[map[i] / 8] & bit)
			return -EINVAL;
		used[map[i] / 8] |= bit;
	}
	return 0;
}

static inline int tm1646_encode(const u8 *segments, unsigned int digits,
				const u8 *map, u8 frame[TM1646_RAM_BYTES])
{
	unsigned int digit, segment;
	int ret;

	if (!frame)
		return -EINVAL;
	memset(frame, 0, TM1646_RAM_BYTES);
	if (!segments || !digits || digits > TM1646_MAX_DIGITS)
		return -EINVAL;
	ret = tm1646_validate_map(map, digits * TM1646_SEGMENTS);
	if (ret)
		return ret;
	for (digit = 0; digit < digits; digit++) {
		for (segment = 0; segment < TM1646_SEGMENTS; segment++) {
			u8 slot = map[digit * TM1646_SEGMENTS + segment];

			if (segments[digit] & (1U << segment))
				frame[slot / 8] |= 1U << (slot % 8);
		}
	}
	return 0;
}

struct tm1646_bus {
	int (*data)(void *ctx, bool high);
	int (*clock)(void *ctx, bool high);
	void (*delay)(void *ctx);
	void *ctx;
};

static inline int tm1646_bus_start(struct tm1646_bus *bus)
{
	int ret;

	ret = bus->data(bus->ctx, true);
	if (ret)
		return ret;
	ret = bus->clock(bus->ctx, true);
	if (ret)
		return ret;
	bus->delay(bus->ctx);
	ret = bus->data(bus->ctx, false);
	if (ret)
		return ret;
	bus->delay(bus->ctx);
	ret = bus->clock(bus->ctx, false);
	bus->delay(bus->ctx);
	return ret;
}

static inline int tm1646_bus_stop(struct tm1646_bus *bus)
{
	int ret;

	ret = bus->clock(bus->ctx, true);
	if (ret)
		return ret;
	bus->delay(bus->ctx);
	ret = bus->data(bus->ctx, false);
	if (ret)
		return ret;
	bus->delay(bus->ctx);
	ret = bus->data(bus->ctx, true);
	bus->delay(bus->ctx);
	return ret;
}

/* The controller has a write-only DIN, not an I2C ACK phase. */
static inline int tm1646_bus_byte(struct tm1646_bus *bus, u8 value)
{
	unsigned int bit;
	int ret;

	for (bit = 0; bit < 8; bit++) {
		ret = bus->clock(bus->ctx, false);
		if (ret)
			return ret;
		ret = bus->data(bus->ctx, value & 1);
		if (ret)
			return ret;
		bus->delay(bus->ctx);
		ret = bus->clock(bus->ctx, true);
		if (ret)
			return ret;
		bus->delay(bus->ctx);
		value >>= 1;
	}
	ret = bus->clock(bus->ctx, false);
	if (ret)
		return ret;
	bus->delay(bus->ctx);
	ret = bus->data(bus->ctx, false);
	bus->delay(bus->ctx);
	return ret;
}

/* The datasheet limits one auto-increment packet to 16 bytes, while RAM
 * spans C0..D1. Initialize both ranges; never enable undefined power-on data.
 */
static inline int tm1646_write(struct tm1646_bus *bus,
							   const u8 frame[TM1646_RAM_BYTES], unsigned int brightness)
{
	unsigned int offset, i, count;
	int ret;
	u8 control;

	if (!bus || !bus->data || !bus->clock || !bus->delay || !frame ||
		brightness > TM1646_BRIGHTNESS_MAX)
		return -EINVAL;
	control = brightness ? 0x88 | (brightness - 1) : 0x80;
	for (offset = 0; offset < TM1646_RAM_BYTES; offset += TM1646_PACKET_BYTES) {
		count = TM1646_RAM_BYTES - offset;
		if (count > TM1646_PACKET_BYTES)
			count = TM1646_PACKET_BYTES;
		ret = tm1646_bus_start(bus);
		if (ret)
			goto fail;
		ret = tm1646_bus_byte(bus, 0xc0 + offset);
		if (ret)
			goto fail;
		for (i = 0; i < count; i++) {
			ret = tm1646_bus_byte(bus, frame[offset + i]);
			if (ret)
				goto fail;
		}
		ret = tm1646_bus_stop(bus);
		if (ret)
			goto fail;
	}
	ret = tm1646_bus_start(bus);
	if (ret)
		goto fail;
	ret = tm1646_bus_byte(bus, control);
	if (ret)
		goto fail;
	ret = tm1646_bus_stop(bus);
	if (!ret)
		return 0;
fail:
	/* Attempt to leave a stopped bus; preserve the original transfer error. */
	tm1646_bus_stop(bus);
	return ret;
}
#endif
