/* SPDX-License-Identifier: GPL-2.0-only */
/* Exact module-exit body. Workqueue/grace-period operations are modeled. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
static int nf_tables_subsys, nf_tables_flowtable_notifier, nf_tables_net_ops;
static int trans_destroy_work, nft_objname_ht;
static unsigned int pending, running, objects, references, stage;
static bool withdrawn;
void nfnetlink_subsys_unregister(void *p) { assert(p == &nf_tables_subsys && stage++ == 0); }
void nft_offload_exit(void) { assert(stage++ == 1); }
void unregister_netdevice_notifier(void *p) { assert(p == &nf_tables_flowtable_notifier && stage++ == 2); }
void nft_chain_filter_fini(void) { assert(stage++ == 3); }
void nft_chain_route_fini(void) { assert(stage++ == 4); }
void unregister_pernet_subsys(void *p) { assert(p == &nf_tables_net_ops && stage++ == 5); withdrawn = true; }
static void complete(unsigned int *batch)
{
	if (!*batch) return;
	assert(references && objects >= *batch);
	objects -= *batch; references--; *batch = 0;
}
void cancel_work_sync(void *p)
{
	assert(p == &trans_destroy_work && stage++ == 6 && withdrawn);
	/* Wait for running work; pending work is cancelled, not executed. */
	complete(&running); pending = 0;
}
void flush_work(void *p)
{
	assert(p == &trans_destroy_work && stage++ == 6 && withdrawn);
	complete(&running); complete(&pending);
}
void rcu_barrier(void) { assert(stage++ == 7); }
void rhltable_destroy(void *p)
{
	assert(p == &nft_objname_ht && stage++ == 8);
	/* Registry users and held namespace references must all be released. */
	assert(!objects && !references && !pending && !running);
}
void nf_tables_core_module_exit(void) { assert(stage++ == 9); }
/* EXIT_BODY */
int main(void)
{
	unsigned int cases = 0;
	for (unsigned int mode = 0; mode < 4; mode++)
		for (unsigned int batch = 1; batch <= 3; batch++) {
			pending = mode & 1 ? batch : 0; running = mode & 2 ? batch : 0;
			objects = pending+running; references = (pending != 0)+(running != 0);
			stage = 0; withdrawn = false;
			nf_tables_module_exit(); assert(stage == 10); cases++;
		}
	assert(cases == 12); puts("PASS 12 actual exit-body cases; modeled workqueue semantics only");
}
