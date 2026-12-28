/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef RTL8189ES_FACTORY_H
#define RTL8189ES_FACTORY_H

/* Shared by the real driver and the host integration fixture. No OTP writer. */
struct rtl8189es_factory {
	unsigned char loaded;
	unsigned char mac[6];
	unsigned char thermal, crystal;
	unsigned char table[7][14];
};

static inline int rtl8189es_factory_decode(struct rtl8189es_factory *out,
		const unsigned char *raw, unsigned long len)
{
	struct rtl8189es_factory p = {0};
	unsigned int i, row;
	if (len != 128 || memcmp(raw, "ER701CAL", 8) || raw[8] != 1)
		return -1;
	for (i = 9; i < 16; i++)
		if (raw[i]) return -1;
	for (i = 122; i < 128; i++)
		if (raw[i]) return -1;
	if ((raw[16] & 1) || !memcmp(raw + 16, "\0\0\0\0\0\0", 6)
		|| raw[22] > 63 || raw[23] > 63)
		return -1;
	memcpy(p.mac, raw + 16, 6);
	p.thermal = raw[22]; p.crystal = raw[23];
	memcpy(p.table, raw + 24, sizeof(p.table));
	for (row = 0; row < 7; row++)
		for (i = 0; i < 14; i++) {
			unsigned char v = p.table[row][i];
			if ((row < 4 && v > 63) || (row == 4 && v)) return -1;
			if (row >= 5 && (v != p.table[row][0] || v >> 4 != (v & 15))) return -1;
		}
	p.loaded = 1;
	*out = p;
	return 0;
}

static inline int rtl8189es_diff(unsigned char v)
{
	int n = v & 15;
	return n & 8 ? n - 16 : n;
}
#endif
