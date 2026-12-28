/* SPDX-License-Identifier: GPL-2.0-only */
/* Three-bit encoder from OpenWrt leds-ws2812b, Copyright 2022 Chuanhong Guo.
 * Four-bit transport follows preserved stock waveform evidence, not a chip ID.
 * Caller supplies four writable bytes; return zero without writing for bad width.
 */
#ifndef SC_SPI_RGB_ENCODING_H
#define SC_SPI_RGB_ENCODING_H
#include <linux/types.h>

static inline unsigned int spi_rgb_encode(u8 *out, u8 value, unsigned int bits)
{
	static const u8 high[] = { 0x92, 0x93, 0x9a, 0x9b, 0xd2, 0xd3, 0xda, 0xdb };
	static const u8 middle[] = { 0x49, 0x4d, 0x69, 0x6d };
	static const u8 low[] = { 0x24, 0x26, 0x34, 0x36, 0xa4, 0xa6, 0xb4, 0xb6 };
	unsigned int i;

	if (bits == 3) {
		out[0] = high[value >> 5];
		out[1] = middle[(value >> 3) & 3];
		out[2] = low[value & 7];
		return 3;
	}
	if (bits != 4)
		return 0;
	for (i = 0; i < 4; i++)
		out[i] = 0x88 | ((value & (1U << (7 - 2 * i))) ? 0x40 : 0) |
			 ((value & (1U << (6 - 2 * i))) ? 0x04 : 0);
	return 4;
}
#endif
