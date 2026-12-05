<script>
  // Spell / scroll / innate modal (was spell_modal). base: the PC's or a
  // retainer's action prefix; idp: overlay-id prefix (a retainer's own).
  import Overlay from '../../components/Overlay.svelte';
  import DetailCard from '../../components/DetailCard.svelte';
  import { md } from '../../lib/format.js';

  let { row, base, idp = '' } = $props();
</script>

<Overlay id={idp + row.modal_id} label={row.display_name}>
  <div class="ov-head">
    <h3>{row.display_name}{#if row.source_kind !== 'class'} <span style="font-weight:400;font-size:.75em;color:var(--faint)">{row.source_label}</span>{/if}</h3>
    <button class="x" data-close>×</button>
  </div>
  <div class="ov-body">
    <div class="prose">{@html md(row.source_kind === 'innate' ? row.ability_text : row.description)}</div>

    {#if row.source_kind === 'class'}
      {#if row.ready_slots?.length || row.spent_slots?.length}
        <div class="row-actions">
          {#if row.ready_slots?.length}
            <form method="post" action="{base}/spells/cast" style="display:inline">
              <input type="hidden" name="class_id" value={row.class_id}>
              <input type="hidden" name="slot_index" value={row.ready_slots[0]}>
              <button class="btn solid" type="submit" data-close>Cast</button>
            </form>
          {/if}
          {#if row.spent_slots?.length}
            <form method="post" action="{base}/spells/restore" style="display:inline">
              <input type="hidden" name="class_id" value={row.class_id}>
              <input type="hidden" name="slot_index" value={row.spent_slots[0]}>
              <button class="btn" type="submit" data-close>Restore</button>
            </form>
          {/if}
          <form method="post" action="{base}/spells/clear" style="display:inline">
            <input type="hidden" name="class_id" value={row.class_id}>
            <input type="hidden" name="slot_index" value={[...(row.ready_slots ?? []), ...(row.spent_slots ?? [])][0]}>
            <button class="btn" type="submit" data-close>Clear</button>
          </form>
        </div>
      {:else}
        <p class="hint" style="margin:0">Memorise this spell from the
          <button class="btn" data-drawer="{idp}drawer-spells" style="font-size:10px;padding:3px 7px;">Manage Spells</button> drawer.</p>
      {/if}
    {:else if row.source_kind === 'scroll'}
      {#if row.castable}
        <div class="row-actions">
          <form method="post" action="{base}/spell-sources/cast" style="display:inline">
            <input type="hidden" name="instance_id" value={row.scroll_instance_id}>
            <input type="hidden" name="spell_id" value={row.spell_id}>
            <button class="btn solid" type="submit" data-close>Cast (expends a charge)</button>
          </form>
        </div>
      {/if}
    {:else if row.source_kind === 'innate'}
      {#if row.spell_detail}
        <details style="margin-top:10px">
          <summary>Spell details</summary>
          <div style="margin-top:6px"><DetailCard card={row.spell_detail} /></div>
        </details>
      {/if}
      <p class="hint" style="margin:10px 0 0">{row.ready} / {row.max_uses} uses remaining today · resets on rest.</p>
      <div class="row-actions">
        <form method="post" action="{base}/innate/spend" style="display:inline">
          <input type="hidden" name="ability_id" value={row.ability_id}>
          <button class="btn solid" type="submit" data-close disabled={row.ready === 0}>Use</button>
        </form>
        <form method="post" action="{base}/innate/restore" style="display:inline">
          <input type="hidden" name="ability_id" value={row.ability_id}>
          <button class="btn" type="submit" data-close disabled={row.used === 0}>Restore</button>
        </form>
      </div>
    {/if}
  </div>
</Overlay>
