# Y5 display application update

The [running-system diagnosis](FRONT-PANEL-DISPLAY-RESTORE.md) supersedes the
earlier PR #56 proposal. Its original candidate remains archived as
`superconsole-apk-publication-y5-display-20261206t214609z-a01d`.

## Software evidence

The controller built source `b2e10ddf` with `openwrt-25.12.6 / apks-y5-indicators`
and signed the resulting packages with `superconsole-apk-publication / y5-display`.
The two jobs below archived on the NAS and released their compiler workspaces.

* `openwrt-25.12.6-apks-y5-indicators-20261215t153314z-047b`
* `superconsole-apk-publication-y5-display-20261215t153431z-429e`

| Package | Version | Signed SHA-256 |
|---|---|---|
| superconsole-indicators | 0.1.0-r5 | `961e49aec71a91bcb7d19581227de3627277fe6eff7e07e81f187cf2aa5dd2fd` |
| superconsole-y5-front-panel | 1.0.0-r2 | `f3701ea243049a75351a7b30dbd0a21db8bf5aba9962e9e699bb4fb6e996c005` |
| luci-app-superconsole-heritage | 0.3.2-r13 | `1406b36be47fcd8c2acd88c656c1febc4dec421e400427437cd4428ddb1a3c97` |

The SDK's Lua interpreter passed 223 checks. The common LuCI indicator and
overview tests passed 20 and 79 checks respectively. The signer verified
payload preservation, package signatures and index loading. Empty trust and
tampered packages were rejected. All 14 build and 19 publication artifacts
matched their NAS manifests.

## Hardware evidence

A booted on the common kernel with Ethernet at 2.5 Gb/s and cellular on
`ccmni1`. Three bound pings passed after the LAN change. The standalone B
boot and immutable root still matched the r43 hashes. The installed Cellular
Network view matched main. A verified all three APKs with its enrolled key.
The offline solver proposed just these three upgrades, keeping core r21 and
radiod r38. A replay of an observed five-carrier LTE sample at −115 dBm
produced 36, system blue, 4G green and the 5G warning channel.

On 15 December 2026 the owner authorised marking A successful, upgrading the
three applications and exercising the front panel. The one-shot Y5 acceptance
procedure reset A's count to zero and set its success flag. Full readback matched
the expected record including the unchanged B fields. The offline APK solver
upgraded exactly the three packages above. Both boot images and B's immutable
root retained their original hashes. The boot ID, network and firewall files
were unchanged. After the tests, Ethernet reported 2.5 Gb/s, CCCI was ready,
and all five echoes bound to the cellular interface succeeded.

## Panel exercise on A

The installed adapter drove the following sequence with temporary in-memory
inputs. Readback covered the line-display message, brightness and all declared
lamp channels. The modem remained on LTE throughout.

| Digits | Level | Test state | Active status channels |
|---|---|---|---|
| 88 | 8 | NSA | System blue, 4G blue, 5G blue |
| 07 | 2 | SA | System blue, 5G green |
| Blank | 0 | Signal unavailable | System blue |
| 50 | 5 | Single-carrier LTE | System blue, 4G amber, 5G warning |

On stop, procd needed its five-second termination timeout to end the previous
worker. The test waited for it to exit before driving the panel. The service
then resumed with one worker, enabled at startup, refresh 15 seconds and
brightness 5. Five observations over 20 seconds matched a live LTE reading
of −106 dBm, score 49, five carriers, 4G green and 4G amber off. Both LuCI
resource hashes matched the release sources. There were no pending settings.

The owner watched the physical panel during the test and confirmed that
both the digits and lamps looked correct. SA and NSA were exercised as
indicator states. Live cellular observations during this trial were LTE.
