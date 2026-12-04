<script>
  // Per-item modal (was item_modal): id modal-item-<idPrefix>-<row id>.
  // `state` drives which actions show (see InvRowActions).
  import { getContext } from 'svelte';
  import Overlay from '../../components/Overlay.svelte';
  import DetailCard from '../../components/DetailCard.svelte';
  import InvRowActions from './InvRowActions.svelte';
  import { md } from '../../lib/format.js';

  let { row, state, idPrefix, urlPrefix, loadOptions = null, attack = null, srcId = '', movable = true } = $props();
  const inv = getContext('inv');
  // barding in the pack: put it straight on an animal it fits
  const steeds = $derived(state === 'carried' ? (inv?.bardingFor?.(row.id) ?? []) : []);
  const charBase = $derived(inv?.character_id ? `/character/${inv.character_id}` : '');

  const rid = $derived(row.instance_id || row.id);
  // /inventory prefix: strip a trailing /equipment (sheet) or use as-is (retainer).
  const invPrefix = $derived(urlPrefix.endsWith('/equipment')
    ? urlPrefix.replace('/equipment', '') + '/inventory' : urlPrefix);
</script>

<Overlay id="modal-item-{idPrefix}-{rid}" label={row.name}>
  <div class="ov-head"><h3>{row.name}</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    {#if row.detail}<DetailCard card={row.detail} />{:else if row.description}<div class="prose">{@html md(row.description)}</div>{/if}
    {#if loadOptions && loadOptions.length}
      <div class="ov-section">
        <h4>Ammunition</h4>
        <p class="muted small" style="margin:0 0 6px">
          {#if attack && attack.unloaded}<span class="tag stamp">Unloaded</span>
          {:else if attack && attack.loaded_ammo_name}Loaded: <strong>{attack.loaded_ammo_name}</strong>
          {:else}<span class="tag stamp">Unloaded</span>{/if}
        </p>
        <form method="post" action="{inv.ammo_url_prefix}/ammo/load" class="inline-form">
          <input type="hidden" name="weapon_instance_id" value={rid}>
          <select name="ammo_instance_id">
            {#each loadOptions as opt (opt.instance_id)}
              <option value={opt.instance_id}>{opt.name} ({opt.count})</option>
            {/each}
          </select>
          <button class="btn" type="submit">Load</button>
        </form>
        <form method="post" action="{inv.ammo_url_prefix}/ammo/unload" class="inline-form">
          <input type="hidden" name="weapon_instance_id" value={rid}>
          <button class="btn link" type="submit">Unload</button>
        </form>
      </div>
    {/if}
    {#if steeds.length && charBase}
      <div class="ov-section">
        <h4>Barding</h4>
        <div class="row-actions">
          {#each steeds as a (a.instance_id)}
            <form method="post" action="{charBase}/animal/{a.instance_id}/armor" class="inline-form">
              <input type="hidden" name="armor_id" value={row.id}>
              <button class="btn" type="submit">Put on {a.name}{#if a.armor_id} (swap){/if}</button>
            </form>
          {/each}
        </div>
      </div>
    {/if}
    <div class="row-actions"><InvRowActions {row} {invPrefix} {state} equipped={state === 'equipped'}
      showRemove={state === 'carried' || state === 'stashed'} {srcId} {movable} /></div>
  </div>
</Overlay>
