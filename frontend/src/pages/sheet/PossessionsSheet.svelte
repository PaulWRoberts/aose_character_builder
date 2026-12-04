<script>
  // Sheet III · Possessions: everything, organised by location (as today); the
  // purse of Carried coins, wealth, the encumbrance bar, and the company.
  import { encMarks } from '../../lib/sheaf.js';
  import ScrollArea from '../../components/sheaf/ScrollArea.svelte';
  import Ribbon from '../../components/sheaf/Ribbon.svelte';
  import InvPane from './InvPane.svelte';
  import CompanyList from './CompanyList.svelte';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const cid = $derived(data.character_id);
  const base = $derived(`/character/${cid}`);
  const groupPrefix = (g) => (g.kind === 'carried' || g.kind === 'stashed' ? g.kind : `${g.kind}-${g.id}`);
  // Everything the PC owns, wherever it is stored. A retainer's gear is theirs:
  // it lives on their own sheet (Company ☞ Full sheet), not in this list.
  const ownGroups = $derived(sheet.inventory_groups.filter((g) => g.kind !== 'retainer'));
  const isCarrier = (g) => g.kind === 'animal' || g.kind === 'vehicle';

  const DENOMS = ['pp', 'gp', 'ep', 'sp', 'cp'];
  const carried = $derived(sheet.inventory_groups.find((g) => g.kind === 'carried'));
  const purse = $derived(DENOMS.map((d) => ({ denom: d, count: carried?.coins.find((c) => c.denom === d)?.count ?? 0 })));

  const enc = $derived(sheet.carried_weight_cn !== null && sheet.carried_weight_cn !== undefined);
  const fillPct = $derived(enc && sheet.max_load > 0 ? Math.min(100, (sheet.carried_weight_cn / sheet.max_load) * 100) : 0);
  const marks = $derived(encMarks(sheet.encumbrance_table?.thresholds ?? [], sheet.max_load));
  const over = $derived(sheet.movement_base === 0);
  // The state word is the engine's own current row: basic mode names the
  // treasure column, detailed mode the weight band and its movement rate.
  const encState = $derived.by(() => {
    const t = sheet.encumbrance_table;
    if (over) return 'over-encumbered';
    if (!t) return null;
    if (t.mode === 'basic') return t.columns[t.current_col]?.toLowerCase() ?? null;
    const row = t.rows.find((r) => r.is_current_row);
    return row ? `${row.label} cn · ${row.movements[0]}′` : null;
  });
</script>

<div class="strip"><h1>Possessions</h1><span class="of">of <b>{sheet.name}</b></span>
  <span class="r"><button type="button" class="f hot" data-modal="modal-wealth"><span class="k">Wealth:</span><span class="v num">{sheet.total_wealth_gp.toLocaleString('en-GB')} gp ☞</span></button></span></div>
<div class="cols2">
  <div class="fcol">
    <Ribbon text="Equipment">
      {#snippet tools()}
        <button type="button" class="mini" data-drawer="drawer-equip"><span class="gem"></span>Shop</button>
        <button type="button" class="mini" data-drawer="drawer-equip"><span class="gem"></span>Manage</button>
      {/snippet}
    </Ribbon>
    <ScrollArea style="flex:1" label="Equipment by location">
      <div class="inv-accordion">
        {#each ownGroups as group (`${group.kind}:${group.id ?? ''}`)}
          <InvPane {group} prefix={groupPrefix(group)} open={true} meta={sheet.item_meta ?? {}} pursed
                   hideEmpty={!isCarrier(group)} card={isCarrier(group) ? `modal-companion-${group.id}` : null} />
        {/each}
        <details class="inv-pane" data-pane-kind="other" open>
          <summary class="inv-pane-head">
            <span class="inv-pane-name">Other Possessions</span>
            <span class="inv-pane-summary">{sheet.other_possessions.length} note{sheet.other_possessions.length === 1 ? '' : 's'}</span>
          </summary>
          <div class="inv-pane-body">
            <ul class="inv-list">
              {#each sheet.other_possessions as item, i (i)}
                <li><span>{item}</span>
                  <form method="post" action="{base}/possessions/remove" class="rm">
                    <input type="hidden" name="index" value={i}>
                    <button type="submit" class="x-ink" title="Remove" aria-label="Remove {item}">×</button>
                  </form>
                </li>
              {/each}
              <li class="add">
                <form method="post" action="{base}/possessions/add" data-reset>
                  <input type="text" name="text" placeholder="Custom item (e.g. bronze key)…" aria-label="Custom item">
                  <button type="submit" class="mini"><span class="gem"></span>Add</button>
                </form>
              </li>
            </ul>
          </div>
        </details>
      </div>
    </ScrollArea>
  </div>

  <div class="fcol">
    <Ribbon text="Purse" />
    <div class="purse">
      {#each purse as c (c.denom)}
        {#if c.count > 0}
          <button type="button" class="coin" data-modal="modal-coin-carried--{c.denom}" aria-label="{c.count} {c.denom} carried">
            <span class="c num">{c.count > 9999 ? `${Math.floor(c.count / 1000)}k` : c.count}</span><span class="cap">{c.denom}</span></button>
        {:else}
          <span class="coin empty"><span class="c num">—</span><span class="cap">{c.denom}</span></span>
        {/if}
      {/each}
    </div>
    <p class="hint purse-note">Carried coins — the ones the shop spends. Treasure elsewhere is listed by its location.</p>

    {#if enc}
      <button type="button" class={['enc', 'hot', over && 'over']} data-modal={sheet.encumbrance_table ? 'modal-encumbrance' : undefined}>
        <span class="f"><span class="k">Encumbrance:</span><span class="v"><span class="num">{sheet.carried_weight_cn.toLocaleString('en-GB')}</span> cn carried{#if encState}{' — '}<i>{encState}</i>{/if}</span></span>
        <span class="encbar"><i style="width:{fillPct.toFixed(1)}%"></i>{#each marks as m (m.cn)}<b style="left:{m.pct}%"></b>{/each}</span>
        <span class="marks">{#each marks as m (m.cn)}<span style="left:{m.pct}%">{m.cn}</span>{/each}<span class="max">{sheet.max_load.toLocaleString('en-GB')} max</span></span>
        {#if over}<span class="over">Over-encumbered — drop or stash items to move.</span>{/if}
      </button>
    {/if}

    {#if sheet.companions}
      <Ribbon text="Company" style="margin-top:10px">
        {#snippet tools()}
          {#if sheet.retainer_class_options?.length}
            {#if sheet.companions.retainers.length < sheet.companions.max_retainers}
              <button type="button" class="mini" data-modal="modal-hire"><span class="gem"></span>Hire</button>
            {:else}
              <span class="mini muted" title="Charisma {sheet.abilities.find((a) => a.ability === 'CHA')?.score} allows {sheet.companions.max_retainers} retainer{sheet.companions.max_retainers === 1 ? '' : 's'}">Hire · at Charisma limit</span>
            {/if}
          {/if}
        {/snippet}
      </Ribbon>
      <ScrollArea style="flex:1" label="Company">
        <CompanyList {sheet} />
      </ScrollArea>
    {/if}
  </div>
</div>
