/* Offline routing boundary: keep private struct net fields inside stock code.
 * Requires the caller's RCU read section. The result is borrowed (NOREF), and
 * must not escape that section. Full target flow/result ABI is still gated.
 */
#ifndef SC_ROUTE_VIEW54_H
#define SC_ROUTE_VIEW54_H
#include <net/ip_fib.h>
#include <net/ip6_route.h>
#if defined(SC_NFT_UKL_54_OFFLINE) == defined(SC_NFT_NATIVE_REFERENCE)
#error "Select exactly one explicit route ABI profile"
#endif
#ifndef CONFIG_IP_MULTIPLE_TABLES
#error "The exported rules entry point needs multiple-table support"
#endif
static inline int sc_fib4_lookup54(struct net *net, struct flowi4 *flow,
				 struct fib_result *res, unsigned int flags)
{
	return __fib_lookup(net, flow, res, flags | FIB_LOOKUP_NOREF);
}
/* Normal lookup returns an owned dst. Release once, including error routes.
 * This deliberately does not expose a NOREF option to new callers.
 */
static inline struct dst_entry *sc_route6_owned54(struct net *net, struct flowi6 *flow)
{
	return ip6_route_lookup(net, flow, NULL, 0);
}
#endif
