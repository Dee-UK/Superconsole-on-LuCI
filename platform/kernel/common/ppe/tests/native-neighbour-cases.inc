/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual native route constructors/parser; lookup, locking and references modeled. */
static unsigned check_neighbour_routes(void)
{
 unsigned count = 0;
 const u8 source_mac[6] = {2, 0, 0, 0, 0, 1};
 const u8 target_mac[6] = {6, 0, 0, 0, 0, 2};
 struct net_device dest = {.dev_addr = source_mac, .index = 91};
 struct dst_entry dst = {0};

 for (unsigned nat = 0; nat < 4; nat++)
  for (unsigned dir = 0; dir < 2; dir++)
   for (unsigned state = 0; state < 256; state++) {
    struct flow_offload flow = {0};
    struct flow_rule rule;
    struct flow_cls_offload cls;
    struct flow_dissector dissector;
    struct keys key, mask;
    struct nf_flow_rule nf = {.rule = &rule};
    struct mtk_ppe_flow_request request;
    struct flow_offload_tuple *original = &flow.tuplehash[0].tuple;
    struct flow_offload_tuple *reply = &flow.tuplehash[1].tuple;
    struct flow_offload_tuple *tuple = &flow.tuplehash[dir].tuple;
    struct flow_offload_tuple *other = &flow.tuplehash[!dir].tuple;
    __be32 src, daddr;
    __be16 sport, dport;

    init(&cls, &rule, &dissector, &key, &mask);
    original->src_v4.s_addr = htonl(0x0a000001);
    original->dst_v4.s_addr = htonl(0xc0000201);
    original->src_port = htons(1025);
    original->dst_port = htons(443);
    reply->src_v4.s_addr = nat & 2 ? htonl(0xc6336401) : original->dst_v4.s_addr;
    reply->dst_v4.s_addr = nat & 1 ? htonl(0xcb007101) : original->src_v4.s_addr;
    reply->src_port = nat & 2 ? htons(8443) : original->dst_port;
    reply->dst_port = nat & 1 ? htons(40000) : original->src_port;
    original->l4proto = reply->l4proto = IPPROTO_TCP;
    original->xmit_type = reply->xmit_type = FLOW_OFFLOAD_XMIT_NEIGH;
    tuple->l3proto = AF_INET;
    tuple->iifidx = 17;
    tuple->out.hw_ifidx = -99; /* A NEIGH route must never use direct output. */
    tuple->dst_cache = &dst;
    other->iifidx = dest.index;
    flow.flags = ((nat & 1) ? 1UL << NF_FLOW_SNAT : 0) |
                 ((nat & 2) ? 1UL << NF_FLOW_DNAT : 0);
    redirect_device = &dest;
    neighbour_available = true;
    neighbour_device = &dst;
    neighbour_address = other->src_v4.s_addr;
    neighbour_value.nud_state = state;
    memcpy(neighbour_value.ha, target_mac, sizeof(target_mac));
    assert(!construct_match(&rule, &dissector, &key, &mask, tuple));

    int ret = construct_route(&nf, &flow, dir);
    if (state & NUD_VALID) {
     assert(!ret && !mtk_ppe_flow_rule_parse(&cls, &request));
     assert(request.redirect == &dest && dest.refs == 1);
     assert(!memcmp(request.ipv4.source_mac, source_mac, 6));
     assert(!memcmp(request.ipv4.dest_mac, target_mac, 6));
     assert(request.ingress_ifindex == 17);
     assert(request.ipv4.original.src == ntohl(tuple->src_v4.s_addr));
     assert(request.ipv4.original.dst == ntohl(tuple->dst_v4.s_addr));
     assert(request.ipv4.original.sport == ntohs(tuple->src_port));
     assert(request.ipv4.original.dport == ntohs(tuple->dst_port));
     src = dir ? ((nat & 2) ? original->dst_v4.s_addr : reply->src_v4.s_addr) :
                 ((nat & 1) ? reply->dst_v4.s_addr : original->src_v4.s_addr);
     daddr = dir ? ((nat & 1) ? original->src_v4.s_addr : reply->dst_v4.s_addr) :
                   ((nat & 2) ? reply->src_v4.s_addr : original->dst_v4.s_addr);
     sport = dir ? ((nat & 2) ? original->dst_port : reply->src_port) :
                   ((nat & 1) ? reply->dst_port : original->src_port);
     dport = dir ? ((nat & 1) ? original->src_port : reply->dst_port) :
                   ((nat & 2) ? reply->src_port : original->dst_port);
     assert(request.ipv4.translated.src == ntohl(src));
     assert(request.ipv4.translated.dst == ntohl(daddr));
     assert(request.ipv4.translated.sport == ntohs(sport));
     assert(request.ipv4.translated.dport == ntohs(dport));
    } else {
     assert(ret < 0 && !dest.refs);
    }
    assert(!neighbour_refs && !neighbour_lock_depth);
    count++;

    /* Each failure must release any earlier source/redirect references. */
    if (state == NUD_NOARP) {
     neighbour_available = false;
     assert(construct_route(&nf, &flow, dir) < 0 && !dest.refs);
     assert(!neighbour_refs && !neighbour_lock_depth);count++;
     neighbour_available = true;
     redirect_device = NULL;
     assert(construct_route(&nf, &flow, dir) < 0 && !dest.refs);
     assert(!neighbour_refs && !neighbour_lock_depth);count++;
     redirect_device = &dest;
     dev_lookup_calls = 0;dev_lookup_fail = 2; /* redirect after valid source */
     assert(construct_route(&nf, &flow, dir) < 0 && !dest.refs);
     assert(!neighbour_refs && !neighbour_lock_depth);count++;
     dev_lookup_fail = 0;
    }
    for (unsigned i = 0; i < rule.action.num_entries; i++)
     if (rule.action.entries[i].id == FLOW_ACTION_REDIRECT)
      dev_put(rule.action.entries[i].dev);
    assert(!dest.refs);
   }
 redirect_device = NULL;
 return count;
}
