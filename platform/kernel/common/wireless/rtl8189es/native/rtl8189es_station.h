/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef RTL8189ES_STATION_H
#define RTL8189ES_STATION_H

/* RTL8188E descriptors: CCK/OFDM0..11, single-stream HT MCS0..7 at12..19.
 * Values outside this hardware's domain remain unavailable, never zero rates.
 */
static inline bool rtl8189es_rate_info(struct rate_info *out, u8 raw, u8 bw, bool sgi)
{
	static const u16 legacy[] = {10, 20, 55, 110, 60, 90, 120, 180, 240, 360, 480, 540};
	memset(out, 0, sizeof(*out));
	raw &= 0x7f;
	if (raw > 19 || bw > CHANNEL_WIDTH_40)
		return false;
	out->bw = RATE_INFO_BW_20;
	if (raw < 12) {
		out->legacy = legacy[raw];
		return true;
	}
	out->mcs = raw - 12;
	out->nss = 1;
	out->flags = RATE_INFO_FLAGS_MCS;
	if (sgi)
		out->flags |= RATE_INFO_FLAGS_SHORT_GI;
	if (bw == CHANNEL_WIDTH_40)
		out->bw = RATE_INFO_BW_40;
	return true;
}

static inline void rtl8189es_record_rx_rate(struct sta_info *sta, u8 rate, u8 bw, u8 sgi)
{
	sta->rtl8189es_rx_rate = rate;
	sta->rtl8189es_rx_bw = bw;
	sta->rtl8189es_rx_sgi = !!sgi;
	sta->rtl8189es_rx_valid = bw <= CHANNEL_WIDTH_40 && (rate & 0x7f) <= 19;
}

static inline void rtl8189es_station_stats(_adapter *adapter, struct sta_info *sta,
				struct station_info *info)
{
	u8 bw = adapter->mlmeextpriv.cur_bwmode;
	if (sta->cmn.bw_mode < bw)
		bw = sta->cmn.bw_mode;
	if (sta->sta_stats.tx_pkts && rtl8189es_rate_info(&info->txrate,
			rtw_get_current_tx_rate(adapter, sta), bw,
			rtw_get_current_tx_sgi(adapter, sta)))
		info->filled |= BIT_ULL(NL80211_STA_INFO_TX_BITRATE);
	if (sta->rtl8189es_rx_valid && rtl8189es_rate_info(&info->rxrate,
			sta->rtl8189es_rx_rate, sta->rtl8189es_rx_bw, sta->rtl8189es_rx_sgi))
		info->filled |= BIT_ULL(NL80211_STA_INFO_RX_BITRATE);
	info->tx_bytes = sta->sta_stats.tx_bytes;
	info->rx_bytes = sta->sta_stats.rx_bytes;
	info->tx_packets = sta->sta_stats.tx_pkts;
	info->rx_packets = sta_rx_data_pkts(sta);
	info->tx_failed = sta->sta_stats.tx_fail_cnt;
	info->tx_retries = sta->sta_stats.tx_retry_cnt;
	info->filled |= BIT_ULL(NL80211_STA_INFO_TX_BYTES64) |
		BIT_ULL(NL80211_STA_INFO_RX_BYTES64) |
		BIT_ULL(NL80211_STA_INFO_TX_PACKETS) |
		BIT_ULL(NL80211_STA_INFO_RX_PACKETS) |
		BIT_ULL(NL80211_STA_INFO_TX_FAILED) |
		BIT_ULL(NL80211_STA_INFO_TX_RETRIES);
}
#endif
