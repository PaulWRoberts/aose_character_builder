<script>
  // Unified stackable actions (was stack_actions + inventory.js). One quantity
  // box (default = stack size, clamped 1..count) drives every action form.
  import { flushSync } from 'svelte';
  import MoveDest from './MoveDest.svelte';
  import { int } from '../../lib/format.js';
  import { app } from '../../lib/state.svelte.js';

  let {
    moveUrl, ref, curKind, curId = '', count,
    sellable = false, consumable = false, droppable = false, droppableCoin = false,
    sellUrl = '', consumeUrl = '', dropUrl = '',
    sellGp = 0, costGp = 0, canRefund = true,
  } = $props();

  let qtyInput = $derived.by(() => { void app.dataVersion; return count; });
  const qty = $derived.by(() => {
    let q = parseInt(qtyInput, 10);
    if (Number.isNaN(q)) q = count;
    return Math.max(1, Math.min(q, count));
  });

  let sellMode = $derived.by(() => { void app.dataVersion; return ''; });
  function onSell(event) {
    const select = event.currentTarget;
    if (!select.value) return;
    flushSync(() => { sellMode = select.value; });
    select.form?.requestSubmit();
  }
</script>

<div class="stack-actions" data-max={count}>
  {#if count > 1}
    <label class="stack-qty-label">Qty
      <input type="number" class="stack-qty" bind:value={qtyInput} min="1" max={count} step="1">
    </label>
  {/if}

  <form method="post" action={moveUrl} class="inline-form move-form">
    <input type="hidden" name="category" value={ref.category}>
    {#if ref.category === 'coin'}<input type="hidden" name="denom" value={ref.id}>
    {:else}<input type="hidden" name="instance_id" value={ref.id}>{/if}
    <input type="hidden" name="src_kind" value={curKind}>
    <input type="hidden" name="src_id" value={curId || ''}>
    <input type="hidden" name="count" value={qty}>
    <MoveDest {ref} {curKind} {curId} />
  </form>

  {#if sellable}
    <form method="post" action={sellUrl} class="inline-form sell-form">
      <input type="hidden" name="category" value={ref.category}>
      <input type="hidden" name="instance_id" value={ref.id}>
      <input type="hidden" name="count" value={qty}>
      <input type="hidden" name="mode" value={sellMode}>
      <select class="sell-dest" value={sellMode} onchange={onSell}>
        <option value="" disabled selected>Sell…</option>
        <option value="sell">+{sellGp}&nbsp;gp&nbsp;ea (half price)</option>
        {#if canRefund}<option value="refund">+{int(costGp)}&nbsp;gp&nbsp;/bundle (refund)</option>{/if}
      </select>
    </form>
  {/if}
  {#if sellable || droppable}
    <form method="post" action={sellUrl} class="inline-form drop-form">
      <input type="hidden" name="category" value={ref.category}>
      <input type="hidden" name="instance_id" value={ref.id}>
      <input type="hidden" name="count" value={qty}>
      <button type="submit" name="mode" value="drop" class="btn btn-inline danger" title="Throw away — no gold back">Drop</button>
    </form>
  {:else if droppableCoin}
    <form method="post" action={dropUrl} class="inline-form drop-form">
      <input type="hidden" name="denom" value={ref.id}>
      <input type="hidden" name="loc_kind" value={curKind}>
      <input type="hidden" name="loc_id" value={curId || ''}>
      <input type="hidden" name="count" value={-qty} class="stack-neg-count">
      <button type="submit" class="btn btn-inline danger">Drop</button>
    </form>
  {/if}

  {#if consumable}
    <form method="post" action={consumeUrl} class="inline-form">
      <input type="hidden" name="category" value={ref.category}>
      <input type="hidden" name="instance_id" value={ref.id}>
      <button type="submit" class="btn btn-inline">Use one</button>
    </form>
  {/if}
</div>
