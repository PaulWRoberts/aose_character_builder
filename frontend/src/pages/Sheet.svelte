<script>
  // The live character sheet: a sheaf of fixed sheets (I The Record, II
  // Particulars, III Possessions, IV Grimoire for casters). Every action is a
  // form the global submit handler posts with fetch; the fresh payload
  // re-renders here, and the sheet on top stays on top.
  import { onMount, setContext } from 'svelte';
  import { title } from '../lib/format.js';
  import Overlay from '../components/Overlay.svelte';
  import EquipmentUI from '../components/EquipmentUI.svelte';
  import Sheaf from '../components/sheaf/Sheaf.svelte';
  import RecordSheet from './sheet/RecordSheet.svelte';
  import ParticularsSheet from './sheet/ParticularsSheet.svelte';
  import PossessionsSheet from './sheet/PossessionsSheet.svelte';
  import GrimoireSheet from './sheet/GrimoireSheet.svelte';
  import LevelupChoices from './sheet/LevelupChoices.svelte';
  import SpellsDrawer from './sheet/SpellsDrawer.svelte';
  import PowersDrawer from './sheet/PowersDrawer.svelte';
  import SheetModals from './sheet/SheetModals.svelte';
  import InventoryModals from './sheet/InventoryModals.svelte';
  import CompanionSheets from './sheet/CompanionSheets.svelte';
  import RetainerSheet from './sheet/RetainerSheet.svelte';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const cid = $derived(data.character_id);
  const base = $derived(`/character/${cid}`);

  // A retainer's own sheaf, laid in place of the PC's. Client-side view state:
  // every retainer action 303s to this same page, which re-renders without a
  // remount, so the view survives its own posts. It pushes a history entry so
  // the browser's Back returns to the PC; a dismissed retainer drops the view.
  let retainerId = $state(null);
  let startLeaf = $state(null);
  const retainer = $derived(retainerId ? sheet.companions?.retainers.find((r) => r.id === retainerId) ?? null : null);
  function openRetainer(rid) {
    retainerId = rid;
    window.history.pushState({ aoseRetainer: rid }, '');
    window.scrollTo(0, 0);
  }
  function closeRetainer() {
    if (window.history.state?.aoseRetainer) window.history.back();
    else { retainerId = null; startLeaf = 'sheet-3'; }
  }
  setContext('companion-view', { open: openRetainer });
  onMount(() => {
    const onPop = (event) => {
      const rid = event.state?.aoseRetainer ?? null;
      if (!rid && retainerId) startLeaf = 'sheet-3';
      retainerId = rid;
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  });

  setContext('inv', {
    // animals a loose piece of barding (catalog id) fits and could be put on
    bardingFor(catalogId) {
      return (sheet.companions?.animals ?? [])
        .filter((a) => (a.armor_options ?? []).some(([aid]) => aid === catalogId));
    },
    get move_targets() { return data.move_targets; },
    get inv_move_url() { return data.inv_move_url; },
    get ammo_url_prefix() { return data.ammo_url_prefix; },
    get character_id() { return data.character_id; },
  });

  const caster = $derived(sheet.spell_lists.length > 0 || sheet.mental_powers.length > 0);
  const unfilled = $derived(sheet.spell_lists.reduce(
    (n, b) => n + b.levels.reduce((m, l) => m + Math.max(0, l.cap - l.used), 0), 0));
  const leaves = $derived([
    { id: 'sheet-1', label: 'The Record' },
    { id: 'sheet-2', label: 'Particulars' },
    { id: 'sheet-3', label: 'Possessions' },
    ...(caster ? [{ id: 'sheet-4', label: 'Grimoire',
      dot: unfilled ? `${unfilled} slot${unfilled === 1 ? '' : 's'} unmemorised` : null }] : []),
  ]);

  // Share address built client-side so scheme + host match how the viewer arrived.
  let origin = $state('');
  onMount(() => { origin = window.location.origin; });
  let shareInput = $state(null);
  function copyShare() {
    shareInput?.select();
    if (navigator.clipboard) navigator.clipboard.writeText(shareInput.value);
  }
  // a retainer's purse is theirs: Wealth lists only the PC's own locations
  const wealthRows = $derived(sheet.inventory_groups
    .filter((g) => g.kind !== 'retainer')
    .filter((g) => g.coins.length || g.treasure_gems.length || g.treasure_jewellery.length)
    .map((g) => ({
      label: g.label,
      coins: g.coins.map((c) => `${c.count} ${c.denom}`).join(', '),
      gems: g.treasure_gems.reduce((n, x) => n + x.stack_value, 0)
        + g.treasure_jewellery.reduce((n, x) => n + x.effective_value, 0),
    })));
</script>

<svelte:head><title>{sheet.name} — Character Sheet</title></svelte:head>

{#if retainer}
  {#key retainer.id}<RetainerSheet {data} {retainer} onback={closeRetainer} />{/key}
{:else}
  <Sheaf {leaves} key={cid} start={startLeaf}>
    {#snippet page(leaf)}
      {#if leaf.id === 'sheet-1'}<RecordSheet {data} />
      {:else if leaf.id === 'sheet-2'}<ParticularsSheet {data} />
      {:else if leaf.id === 'sheet-3'}<PossessionsSheet {data} />
      {:else}<GrimoireSheet {sheet} {base} group={sheet.inventory_groups.find((g) => g.kind === 'carried')} />{/if}
    {/snippet}
  </Sheaf>
{/if}

<Overlay id="drawer-equip" kind="drawer" tag="aside" label="Manage equipment">
  <div class="ov-head">
    <h3>Market &amp; Workshop</h3>
    <span class="tag purse-tag">{sheet.coins.gp} gp</span>
    <button class="x" data-close>×</button>
  </div>
  <div class="ov-body">
    <EquipmentUI {data} />
  </div>
</Overlay>

{#if data.sharing_available}
  <Overlay id="pop-share" kind="pop" label="Share">
    <h4>Share</h4>
    {#if data.shared}
      <p class="hint">Anyone with this address can read the sheet, but not change it.</p>
      <input type="text" readonly id="share-url" class="share-url" bind:this={shareInput}
             data-path="/character/{data.character_id}" value={origin ? `${origin}/character/${data.character_id}` : ''}
             aria-label="Read-only address">
      <div class="row-actions">
        <button type="button" class="gbtn plain" id="share-copy" onclick={copyShare}>Copy</button>
        <form method="post" action="{base}/share/disable"><button class="gbtn plain" type="submit" aria-pressed="true">Sharing on — turn off</button></form>
      </div>
    {:else}
      <p class="hint">Sharing is off. Turn it on to let anyone read this sheet at its address.</p>
      <form method="post" action="{base}/share/enable"><button class="gbtn" type="submit" aria-pressed="false"><span class="gem"></span>Turn sharing on</button></form>
    {/if}
  </Overlay>
{/if}

<Overlay id="modal-rules" label="Rules in play">
  <div class="ov-head"><h3>Rules in Play</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <table class="bk">
      <tbody>
        <tr><td>Encumbrance</td><td>{title(sheet.encumbrance_mode)}</td></tr>
        {#each sheet.enabled_optional_rules as r (r)}<tr><td>{r}</td><td>on</td></tr>{/each}
      </tbody>
    </table>
    {#if !sheet.enabled_optional_rules.length}<p class="hint">No optional rules — by the book.</p>{/if}
  </div>
</Overlay>

<Overlay id="modal-wealth" label="Wealth">
  <div class="ov-head"><h3>Wealth</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <table class="bk">
      <tbody>
        {#each wealthRows as w (w.label)}
          <tr><td>{w.label}{#if w.coins}: {w.coins}{/if}{#if w.gems} · gems &amp; jewellery {w.gems} gp{/if}</td><td></td></tr>
        {/each}
        <tr class="tot"><td>Total, every location</td><td>{sheet.total_wealth_gp.toLocaleString('en-GB')} gp</td></tr>
      </tbody>
    </table>
  </div>
</Overlay>

{#if sheet.level_choices.length}
  <Overlay id="modal-levelchoices" label="Level-up choices">
    <div class="ov-head"><h3>Level-up Choices</h3><button class="x" data-close>×</button></div>
    <div class="ov-body"><LevelupChoices {sheet} characterId={cid} /></div>
  </Overlay>
{/if}

<SpellsDrawer {sheet} {base} />
{#if sheet.mental_powers.length}<PowersDrawer {sheet} {base} />{/if}
<SheetModals {data} />
<InventoryModals {data} />
{#if sheet.companions}<CompanionSheets {sheet} characterId={cid} />{/if}
