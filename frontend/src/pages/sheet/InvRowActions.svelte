<script>
  // Per-row actions for item / enchanted / magic rows (was inv_row_actions).
  // `equipped` is the caller's truth for whether this row occupies a slot;
  // `invPrefix` is the /inventory action prefix (or a retainer prefix).
  import { getContext } from 'svelte';
  import StackActions from './StackActions.svelte';
  import { int } from '../../lib/format.js';

  let { row, invPrefix, state, equipped = false, showRemove = true, srcId = '', movable = true } = $props();
  const inv = getContext('inv');

  const cat = $derived(row.category ?? 'item');
  const equippable = $derived(!!row.equippable);
  const hasCharges = $derived(row.charges_remaining !== undefined && row.charges_remaining !== null
    && ['carried', 'retainer', 'equipped'].includes(state));
  const moveSrc = $derived(equipped ? 'carried' : state);
  const isEquippable = $derived(equippable || cat === 'enchanted' || cat === 'magic');
  const qty = $derived(isEquippable || cat === 'enchanted' ? 1 : (row.count ?? 1));
  const costGp = $derived(row.cost_gp ?? 0);
</script>

{#if equipped}
  <form method="post" action="{invPrefix}/unequip" class="inline-form">
    <input type="hidden" name="category" value={cat}>
    <input type="hidden" name="instance_id" value={row.instance_id}>
    <button type="submit" class="btn btn-inline">Unequip</button>
  </form>
{:else if (state === 'carried' || state === 'retainer') && equippable}
  {#if row.class_allowed ?? true}
    <form method="post" action="{invPrefix}/equip" class="inline-form">
      <input type="hidden" name="category" value={cat}>
      <input type="hidden" name="instance_id" value={row.instance_id}>
      <button type="submit" class="btn btn-inline">Equip</button>
    </form>
    {#if row.can_off_hand}
      <form method="post" action="{invPrefix}/equip" class="inline-form">
        <input type="hidden" name="category" value={cat}>
        <input type="hidden" name="instance_id" value={row.instance_id}>
        <input type="hidden" name="slot" value="off_hand">
        <button type="submit" class="btn btn-inline" disabled={!!row.off_hand_blocked}
                title={row.off_hand_blocked ? 'Off hand occupied' : undefined}>Off-hand</button>
      </form>
    {/if}
  {:else}
    <span class="muted small" title="Your class cannot use this item">Not usable</span>
  {/if}
{/if}

{#if hasCharges}
  <span class="muted small">Uses {row.charges_remaining} / {row.charges_max}</span>
  {#if equipped || !equippable}
    <form method="post" action="{invPrefix}/charge" class="inline-form">
      <input type="hidden" name="category" value={cat}>
      <input type="hidden" name="instance_id" value={row.instance_id}>
      <input type="hidden" name="op" value="use">
      <button type="submit" class="btn btn-inline" disabled={row.charges_remaining === 0}>Use one</button>
    </form>
  {/if}
  <form method="post" action="{invPrefix}/charge" class="inline-form">
    <input type="hidden" name="category" value={cat}>
    <input type="hidden" name="instance_id" value={row.instance_id}>
    <input type="hidden" name="op" value="reset">
    <button type="submit" class="btn btn-inline"
            title="Manual recovery or GM adjustment; follow this item's recharge rules"
            disabled={row.charges_remaining === row.charges_max}>Reset uses (GM)</button>
  </form>
{/if}

{#if movable && inv.move_targets !== undefined}
  {#if cat === 'enchanted'}
    <StackActions moveUrl={inv.inv_move_url} ref={{ category: cat, id: row.instance_id }}
                  curKind={moveSrc} curId={srcId} count={qty}
                  droppable={showRemove} sellUrl="{invPrefix}/sell" />
  {:else}
    <StackActions moveUrl={inv.inv_move_url} ref={{ category: cat, id: row.instance_id }}
                  curKind={moveSrc} curId={srcId} count={qty}
                  sellable={showRemove && costGp > 0}
                  droppable={showRemove}
                  consumable={showRemove && !isEquippable && cat === 'item'}
                  sellUrl="{invPrefix}/sell" consumeUrl="{invPrefix}/consume"
                  sellGp={row.sell_gp ?? int(costGp / 2)} {costGp}
                  canRefund={row.can_refund ?? true} />
  {/if}
{/if}
