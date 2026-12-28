/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef RTL8189ES_FACTORY_ADAPTER_H
#define RTL8189ES_FACTORY_ADAPTER_H

static inline void rtl8189es_factory_seed(HAL_DATA_TYPE *h)
{
	const struct rtl8189es_factory *p = &h->rtl8189es_factory;
	unsigned int ch, group;
	unsigned char *map = h->efuse_eeprom_data;
	/* Seed only RAM shadow inputs. The per-channel overlay below preserves the
	 * stock boundary inside the public driver's channel6..8 group exactly. */
	map[0] = 0x29; map[1] = 0x81;
	for (group = 0; group < 6; group++) map[0x10 + group] = 63;
	for (group = 0; group < 5; group++) map[0x16 + group] = 63;
	for (ch = 1; ch <= 14; ch++) {
		group = ch <= 2 ? 0 : ch <= 5 ? 1 : ch <= 8 ? 2 : ch <= 11 ? 3 : 4;
		if (p->table[0][ch-1] < map[0x10 + (ch == 14 ? 5 : group)])
			map[0x10 + (ch == 14 ? 5 : group)] = p->table[0][ch-1];
		if (p->table[2][ch-1] < map[0x16 + group]) map[0x16 + group] = p->table[2][ch-1];
	}
	map[0x1b] = (p->table[5][0] << 4) | (p->table[6][0] & 15);
	map[EEPROM_XTAL_88E] = p->crystal;
	map[EEPROM_THERMAL_METER_88E] = p->thermal;
	memcpy(map + EEPROM_MAC_ADDR_88ES, p->mac, 6);
}

static inline void rtl8189es_factory_identity(HAL_DATA_TYPE *h)
{
	memcpy(h->EEPROMMACAddr, h->rtl8189es_factory.mac, 6);
	h->crystal_cap = h->rtl8189es_factory.crystal;
	h->eeprom_thermal_meter = h->rtl8189es_factory.thermal;
	h->odmpriv.rf_calibrate_info.is_apk_thermal_meter_ignore = 0;
}

static inline void rtl8189es_factory_power(HAL_DATA_TYPE *h)
{
	unsigned int ch;
	const struct rtl8189es_factory *p = &h->rtl8189es_factory;
	for (ch = 0; ch < 14; ch++) {
		h->Index24G_CCK_Base[0][ch] = p->table[0][ch];
		h->Index24G_BW40_Base[0][ch] = p->table[2][ch];
	}
	h->CCK_24G_Diff[0][0] = 0;
	h->OFDM_24G_Diff[0][0] = rtl8189es_diff(p->table[6][0]);
	h->BW20_24G_Diff[0][0] = rtl8189es_diff(p->table[5][0]);
	h->BW40_24G_Diff[0][0] = 0;
}
#endif
