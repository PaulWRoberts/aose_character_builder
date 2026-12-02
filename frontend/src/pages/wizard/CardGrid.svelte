<script>
  // Race / class card grid with the book-entry detail modal (was the
  // wizard_cards.js card controller). Click a card → read the entry → Select.
  // Single grids collapse to the chosen card; multi grids collapse at the cap.
  import Overlay from '../../components/Overlay.svelte';
  import BookEntry from '../../components/BookEntry.svelte';
  import { closeOverlay, openOverlay } from '../../lib/overlay.svelte.js';

  let { items, inputName, multi = false, cap = 0, required = false, card } = $props();

  // Picks reset to the server's view whenever the step data refreshes.
  let picked = $derived(items.filter((it) => it.selected).map((it) => it.id));
  let collapsed = $derived.by(() => { void items; return false; });
  let active = $state(null);

  function sync() {
    collapsed = multi ? picked.length >= cap : picked.length > 0;
  }
  function select(item) {
    if (!item.enabled) return;
    picked = multi ? [...new Set([...picked, item.id])] : [item.id];
    sync();
  }
  function clear(item) {
    picked = multi ? picked.filter((id) => id !== item.id) : [];
    sync();
  }
  function openDetail(event, item) {
    if (event.target.closest('input, .card-clear')) return;
    event.preventDefault();
    active = item;
    openOverlay('wizard-detail', 'modal', event.currentTarget);
  }
  function onInput(event, item) {
    const on = event.currentTarget.checked;
    if (multi) picked = on ? [...picked, item.id] : picked.filter((id) => id !== item.id);
    else picked = on ? [item.id] : [];
    sync();
  }
</script>

<div class={['card-grid', collapsed && 'collapsed']} data-multi={multi ? '' : undefined}
     data-cap={multi ? cap : undefined} data-single={multi ? undefined : ''}>
  {#each items as item (item.id)}
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
    <label class={['card', !item.enabled && 'disabled', picked.includes(item.id) && 'selected']}
           data-detail data-name={item.name} data-available={item.reason ? '0' : '1'}
           data-reason={item.reason || undefined} onclick={(e) => openDetail(e, item)}>
      <input type={multi ? 'checkbox' : 'radio'} name={inputName} value={item.id}
             required={required || undefined} disabled={!item.enabled}
             checked={picked.includes(item.id)} onchange={(e) => onInput(e, item)}>
      {@render card(item)}
      <button type="button" class="card-clear" onclick={(e) => { e.preventDefault(); clear(item); }}>Clear</button>
      <div class="detail-body" hidden><BookEntry entry={item.entry} /></div>
    </label>
  {/each}
</div>

<Overlay id="wizard-detail" label="Detail">
  <div class="ov-head"><h3 data-role="title">{active?.name || 'Detail'}</h3><button class="x" data-close>×</button></div>
  <div class="ov-body" data-role="body">{#if active}<BookEntry entry={active.entry} />{/if}</div>
  <div class="ov-foot">
    <button type="button" class="primary" data-role="select" disabled={!!active?.reason}
            onclick={() => { if (active && !active.reason) select(active); closeOverlay(); }}>{active?.reason ? active.reason : 'Select'}</button>
  </div>
</Overlay>
