// SPDX-License-Identifier: GPL-2.0-only
/* Native policy adapter for the Realtek (2009-2017) regulatory interface.
 * cfg80211 owns policy. The private plan may add restrictions, never remove it.
 */
#include <drv_types.h>
#include <linux/atomic.h>
#include <hal_data.h>
#include <rtw_wifi_regd.h>

#ifdef CONFIG_IOCTL_CFG80211
static void rtl8189es_add_channel_flags(struct ieee80211_channel *ch, u32 limits)
{
	u32 old;

	do {
		old = READ_ONCE(ch->flags);
	} while (cmpxchg(&ch->flags, old, old | limits) != old);
}

/* Called only by the existing serialized channel-plan command handler, after
 * reconstructing its hardware/country envelope. Never mutate cfg80211 policy.
 */
void rtl8189es_sync_channel_plan(struct wiphy *wiphy)
{
	struct rf_ctl_t *rfctl = dvobj_to_rfctl(wiphy_to_dvobj(wiphy));
	unsigned int i, used = 0, count = rfctl->max_chan_nums;

	if (count > ARRAY_SIZE(rfctl->channel_set))
		count = 0;
	for (i = 0; i < count; i++) {
		RT_CHANNEL_INFO entry = rfctl->channel_set[i];
		struct ieee80211_channel *ch = ieee80211_get_channel(wiphy, rtw_ch2freq(entry.ChannelNum));

		if (!ch || (READ_ONCE(ch->flags) & IEEE80211_CHAN_DISABLED) || ch->max_power < 0)
			continue;
		if (READ_ONCE(ch->flags) & (IEEE80211_CHAN_NO_IR | IEEE80211_CHAN_RADAR))
			entry.ScanType = SCAN_PASSIVE;
		rfctl->channel_set[used++] = entry;
	}
	memset(&rfctl->channel_set[used], 0,
	       (ARRAY_SIZE(rfctl->channel_set) - used) * sizeof(rfctl->channel_set[0]));
	rfctl->max_chan_nums = used;
}

void rtw_regd_apply_flags(struct wiphy *wiphy)
{
	struct rf_ctl_t *rfctl = dvobj_to_rfctl(wiphy_to_dvobj(wiphy));
	unsigned int band, i, j, count = rfctl->max_chan_nums;

	if (count > ARRAY_SIZE(rfctl->channel_set))
		count = 0;
	for (band = 0; band < NUM_NL80211_BANDS; band++) {
		struct ieee80211_supported_band *sband = wiphy->bands[band];

		if (!sband)
			continue;
		for (i = 0; i < sband->n_channels; i++) {
			struct ieee80211_channel *ch = &sband->channels[i];
			u32 limits = IEEE80211_CHAN_DISABLED;

			for (j = 0; j < count; j++) {
				if (ch->hw_value != rfctl->channel_set[j].ChannelNum)
					continue;
				limits = rfctl->channel_set[j].ScanType == SCAN_PASSIVE ? IEEE80211_CHAN_NO_IR : 0;
				break;
			}
			/* Negative caps need additional HAL qualification; refuse operation. */
			if (ch->max_power < 0)
				limits |= IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_IR;
			rtl8189es_add_channel_flags(ch, limits);
		}
	}
}

s16 rtl8189es_native_power_limit(struct dvobj_priv *dvobj, s16 requested)
{
	_adapter *primary = dvobj_get_primary_adapter(dvobj);
	struct wiphy *wiphy = dvobj_to_wiphy(dvobj);
	struct ieee80211_channel *ch;
	struct hal_spec_t *spec;
	int cap = 0, ceiling;

	if (!primary || !wiphy)
		return 0;
	spec = GET_HAL_SPEC(primary);
	ch = ieee80211_get_channel(wiphy, rtw_ch2freq(rtw_get_oper_ch(primary)));
	if (!ch || (READ_ONCE(ch->flags) & IEEE80211_CHAN_DISABLED) || ch->max_power < 0 ||
	    !spec->txgi_pdbm || !spec->txgi_max)
		return 0;
	/* Reuse the existing HAL's mBm -> gain-index units, below its sentinel. */
	ceiling = (spec->txgi_max - 1) * MBM_PDBM / spec->txgi_pdbm;
	cap = min_t(s64, (s64)ch->max_power * MBM_PDBM, ceiling);
	if (requested != UNSPECIFIED_MBM)
		cap = min_t(int, cap, requested);
	return cap;
}

static void rtw_reg_notifier(struct wiphy *wiphy, struct regulatory_request *request)
{
	struct dvobj_priv *dvobj = wiphy_to_dvobj(wiphy);
	_adapter *primary = dvobj_get_primary_adapter(dvobj);
	struct rf_ctl_t *rfctl = dvobj_to_rfctl(dvobj);
	int result = _FAIL;

	if (request->initiator == NL80211_REGDOM_SET_BY_USER ||
	    request->initiator == NL80211_REGDOM_SET_BY_COUNTRY_IE)
		result = rtw_set_country(primary, request->alpha2);
	if (result != _SUCCESS)
		result = rtw_set_chplan_cmd(primary, RTW_CMDF_WAIT_ACK, rfctl->ChannelPlan, 0);
	if (result != _SUCCESS) {
		unsigned int band, i;

		/* Preserve the native policy and refuse new operation after command failure. */
		for (band = 0; band < NUM_NL80211_BANDS; band++) {
			struct ieee80211_supported_band *sband = wiphy->bands[band];

			if (sband)
				for (i = 0; i < sband->n_channels; i++)
					rtl8189es_add_channel_flags(&sband->channels[i], IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_IR);
		}
		RTW_WARN("RTL8189ES: native regulatory synchronization failed\n");
		return;
	}
	rtw_regd_apply_flags(wiphy);
}

int rtw_regd_init(struct wiphy *wiphy)
{
	/* No private world domain, policy-flag reset or pre-registration restriction
	 * snapshot. Core processes its signed database and calls this notifier.
	 */
	wiphy->reg_notifier = rtw_reg_notifier;
	return 0;
}
#endif
