/* Accepted Quectel SDK library identities for the SuperConsole radio helpers.
 *
 * Select the SDK explicitly. Preserve the published ABI strings and paths used
 * by the installed capability files.
 * E5 caller ABI equivalence (26 Nov 2026): for every SDK function the helpers import, the
 * RG500L build has the same request constants and the same field offsets on caller-supplied
 * structures as the Y5 build; the only differences are code generation (GOT-indirect calls,
 * out-of-line memset) and offsets into the libraries' own internal state. See
 * docs/mt6890-e5-reconcile/development/E5-CELLULAR-PACKET.md (C4). */
#ifndef SUPERCONSOLE_RADIO_PROFILE_H
#define SUPERCONSOLE_RADIO_PROFILE_H
#if defined(RADIO_PROFILE_RG500L) == defined(RADIO_PROFILE_RG600L)
#error "Select exactly one Quectel SDK profile"
#elif defined(RADIO_PROFILE_RG500L)
#define ABI "e5-qlril-c751236f"
#define LIBRARY "/usr/lib/e5-radio/e5-modem-compat/lib/libqlril.so"
#define LIBRARY_SHA256 "c751236fcf010ec8d0b8d0bc7b7af55a8995e8bf8643904c8eaecae2ce1e74b4"
#define NET_LIBRARY "/usr/lib/e5-radio/e5-modem-compat/lib/libqlnet.so"
#define NET_LIBRARY_SHA256 "202236b61252e139463b8b6bf91ebe5ab2970262779fbd4ba603dfd0ed0b7641"
#else
#define ABI "y5-qlril-273c33c7"
#define LIBRARY "/usr/lib/libqlril.so"
#define LIBRARY_SHA256 "273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9"
#define NET_LIBRARY "/usr/lib/libqlnet.so"
#define NET_LIBRARY_SHA256 "20f5402721fe794bbe37c8474a00792c50cc6efd308a53819aeb175fce499a8f"
#endif
#endif
