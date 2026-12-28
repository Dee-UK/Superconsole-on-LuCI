/* SPDX-License-Identifier: GPL-2.0 */
/* Inserted into the private 5.4 PIPAPO provider by lowmem54.py.
 * The core queues every successful prepare, including an insertion which later
 * fails before it can append an element transaction. Only prepare allocates.
 */
static int nft_pipapo_prepare(const struct nft_set *set)
{
	struct nft_pipapo *priv = nft_set_priv(set);
	struct nft_pipapo_match *clone, *match;

	if (priv->clone)
		return 0;
	match = rcu_dereference_protected(priv->match,
			nft_pipapo_transaction_mutex_held(set));
	clone = pipapo_clone(match);
	if (IS_ERR(clone))
		return PTR_ERR(clone);
	priv->clone = clone;
	return 0;
}

static void nft_pipapo_commit(const struct nft_set *set)
{
	struct nft_pipapo *priv = nft_set_priv(set);
	struct nft_pipapo_match *old, *clone = priv->clone;

	priv->clone = NULL;
	if (!clone)
		return;
	if (!priv->dirty) {
		pipapo_free_match(clone);
		return;
	}
	priv->dirty = false;
	old = rcu_access_pointer(priv->match);
	rcu_assign_pointer(priv->match, clone);
	if (old)
		call_rcu(&old->rcu, pipapo_reclaim_match);
}

static void nft_pipapo_abort(const struct nft_set *set)
{
	struct nft_pipapo *priv = nft_set_priv(set);
	struct nft_pipapo_match *clone = priv->clone;

	priv->clone = NULL;
	priv->dirty = false;
	/* Elements are owned by core transactions, never by this discarded copy.
	 * A failed insertion can leave incomplete maps: do not walk element refs.
	 */
	if (clone)
		pipapo_free_match(clone);
}

static void nft_pipapo_destroy(const struct nft_set *set)
{
	struct nft_pipapo *priv = nft_set_priv(set);
	struct nft_pipapo_match *match, *clone = priv->clone;

	match = rcu_dereference_protected(priv->match, true);
	rcu_barrier();
	/* Deleting a set can leave a valid, unpublished working copy after its
	 * element deletions. It owns the survivors; otherwise the committed copy
	 * owns them. Destroy each element exactly once, then free both tables.
	 */
	if (clone || match)
		nft_set_pipapo_match_destroy(set, clone ? clone : match);
	if (clone)
		pipapo_free_match(clone);
	if (match)
		pipapo_free_match(match);
	priv->clone = NULL;
	priv->match = NULL;
}
