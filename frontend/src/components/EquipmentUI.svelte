<script>
  // Acquisition drawer — Shop · Enchant · Scribe · Treasure (was
  // _equipment_ui.html + its inline scripts). Shared by the sheet drawer and the
  // wizard's equipment step. `data` is the page context; optional keys
  // (spell_sources, valuables, coins_url_prefix, …) gate the sheet-only tabs.
  import { SvelteSet } from 'svelte/reactivity';
  import DetailCard from './DetailCard.svelte';
  import SpellSourceAdd from './SpellSourceAdd.svelte';
  import { app } from '../lib/state.svelte.js';
  import { int } from '../lib/format.js';

  let { data } = $props();

  const has = (key) => data[key] !== undefined;
  const gold = $derived(data.gold ?? 0);
  const prefix = $derived(data.target_url_prefix);
  const allowAdd = $derived(data.shop_allow_add ?? true);

  let tab = $state('shop');
  let query = $state('');
  const q = $derived(query.trim().toLowerCase());
  const matches = (item) => !q || item.name.toLowerCase().includes(q);

  const expanded = new SvelteSet();
  function toggleDetail(event, uid) {
    if (event.target.closest('form, button, a, select')) return;
    if (expanded.has(uid)) expanded.delete(uid); else expanded.add(uid);
  }

  // Enchant: the base list follows the chosen enchantment.
  const choices = $derived(data.enchant_choices ?? []);
  let enchPick = $state('');
  const enchId = $derived(choices.some((c) => c.id === enchPick) ? enchPick : (choices[0]?.id ?? ''));
  let basePick = $state('');
  const enchBases = $derived(choices.find((c) => c.id === enchId)?.bases ?? []);
  const baseId = $derived(enchBases.some((b) => b.id === basePick) ? basePick : (enchBases[0]?.id ?? ''));
</script>

<div class="equip-ui">
  <div class="tabs" id="equip-tabs">
    <button type="button" class={['tab', tab === 'shop' && 'on']} data-tab="shop" onclick={() => { tab = 'shop'; }}>Shop</button>
    {#if data.magic_acquisition}<button type="button" class={['tab', tab === 'enchant' && 'on']} data-tab="enchant" onclick={() => { tab = 'enchant'; }}>Enchant</button>{/if}
    {#if has('spell_sources')}<button type="button" class={['tab', tab === 'scribe' && 'on']} data-tab="scribe" onclick={() => { tab = 'scribe'; }}>Scribe</button>{/if}
    {#if has('valuables')}<button type="button" class={['tab', tab === 'treasure' && 'on']} data-tab="treasure" onclick={() => { tab = 'treasure'; }}>Treasure</button>{/if}
  </div>

  <div data-pane="shop" hidden={tab !== 'shop'}>
    <input type="text" id="shop-search" class="search" placeholder="Search items by name…"
           aria-label="Search items" bind:value={query}>

    {#each data.shop as category (category.id)}
      {@const isMagicCat = category.items.length > 0 && category.items.every((it) => it.magic)}
      {@const shown = category.items.some(matches)}
      {#snippet table()}
        <table class="dtable" data-shop-category={category.id} style:display={shown ? null : 'none'}>
          <thead><tr><th>Item</th><th class="n">Cost</th><th class="n">Wt</th><th></th></tr></thead>
          <tbody>
            {#each category.items as item (item.id)}
              {@const uid = `shop-${category.id}-${item.id}`}
              <tr class={['shop-row', !item.magic && item.cost_gp > gold && 'out']}
                  data-shop-name={item.name.toLowerCase()} data-detail-toggle={uid}
                  aria-expanded={expanded.has(uid) ? 'true' : 'false'}
                  style:display={matches(item) ? null : 'none'}
                  onclick={(e) => toggleDetail(e, uid)}>
                <td>{item.name}{#if item.bundle_count > 1} <span class="tag faint">buys {item.bundle_count}</span>{/if}</td>
                <td class="n">{#if item.magic}—{:else}{int(item.cost_gp)} gp{/if}</td>
                <td class="n">{item.weight_cn > 0 ? item.weight_cn : ''}</td>
                <td class="n">
                  {#if !item.magic}
                    <form method="post" action="{prefix}/buy" class="inline-form">
                      <input type="hidden" name="item_id" value={item.id}>
                      <button class="btn tool dark" type="submit" disabled={item.cost_gp > gold}>Buy</button>
                    </form>
                  {/if}
                  {#if allowAdd}
                    <form method="post" action="{prefix}/add" class="inline-form">
                      <input type="hidden" name="item_id" value={item.id}>
                      <button class="btn link" type="submit" title="Add to inventory without spending gold">add</button>
                    </form>
                  {/if}
                  {#if !item.class_allowed}
                    <span class="muted small" title="Your class cannot use this item">Not usable</span>
                  {/if}
                </td>
              </tr>
              {#if item.detail}
                <tr class={['row-detail', !expanded.has(uid) && 'collapsed']} data-detail-for={uid}>
                  <td colspan="4"><DetailCard card={item.detail} /></td>
                </tr>
              {/if}
            {/each}
          </tbody>
        </table>
      {/snippet}
      {#if isMagicCat}
        <details data-shop-category={category.id} style:display={shown ? null : 'none'}>
          <summary class="shop-cat" style="cursor:pointer;list-style:none;" data-shop-category={category.id}>{category.name}</summary>
          {@render table()}
        </details>
      {:else}
        <div class="shop-cat" data-shop-category={category.id} style:display={shown ? null : 'none'}>{category.name}{#if category.id === 'animals' || category.id === 'vehicles'} <span class="shop-cat-note">— joins your Company, and carries its own load</span>{/if}</div>
        {@render table()}
      {/if}
    {/each}

    {#if has('coins_url_prefix')}
      <div class="ov-section" style="margin-top:12px">
        <h4>Other Possessions</h4>
        <form method="post" action="{data.coins_url_prefix}/possessions/add" class="inline-form" data-reset>
          <input type="text" name="text" placeholder="Custom item (e.g. bronze key)…" style="flex:1;min-width:0;font-size:13px">
          <button type="submit" class="btn">Add</button>
        </form>
      </div>
    {/if}
  </div>

  {#if data.magic_acquisition}
    <div data-pane="enchant" hidden={tab !== 'enchant'}>
      {#if choices.length}
        <div class="ov-section"><h4>Add Enchanted Item <span style="font-weight:400;text-transform:none;letter-spacing:0;color:var(--faint)">— GM grant</span></h4>
          <form method="post" action="{prefix}/add-enchanted" class="enchant-add-form">
            <label class="f"><span class="lab">Enchantment</span>
              <select name="enchantment_id" id="ench-select" value={enchId}
                      onchange={(e) => { enchPick = e.currentTarget.value; basePick = ''; }}>
                {#each choices as c (c.id)}
                  <option value={c.id}>{c.name_template.replace('{base}', '…')} ({c.kind})</option>
                {/each}
              </select>
            </label>
            <label class="f"><span class="lab">Base item</span>
              <select name="base_id" id="ench-base-select" value={baseId}
                      onchange={(e) => { basePick = e.currentTarget.value; }}>
                {#each choices as c (c.id)}
                  {#each c.bases as b (b.id)}
                    <option value={b.id} data-ench={c.id} hidden={c.id !== enchId}>{b.name}</option>
                  {/each}
                {/each}
              </select>
            </label>
            <button class="btn solid" type="submit">Add (GM grant)</button>
          </form>
        </div>
      {/if}
    </div>
  {/if}

  {#if has('spell_sources')}
    <div data-pane="scribe" hidden={tab !== 'scribe'}>
      {#if has('spell_source_add_options') && data.spell_source_add_options}
        <div class="ov-section"><h4>Add Spell Book or Scroll</h4>
          {#key app.dataVersion}
            <SpellSourceAdd options={data.spell_source_add_options} action="{data.coins_url_prefix}/spell-sources/add" />
          {/key}
        </div>
      {/if}
    </div>
  {/if}

  {#if has('valuables')}
    <div data-pane="treasure" hidden={tab !== 'treasure'}>
      {#if has('coins_url_prefix')}
        <div class="ov-section"><h4>Coins</h4>
          <form method="post" action="{data.coins_url_prefix}/coins/add" data-reset>
            <label class="f"><span class="lab">Denomination</span>
              <select name="denom"><option value="gp" selected>gp</option><option value="sp">sp</option><option value="cp">cp</option><option value="ep">ep</option><option value="pp">pp</option></select>
            </label>
            <label class="f"><span class="lab">Amount</span>
              <input type="number" name="count" value="10" min="1" style="width:4rem">
            </label>
            <input type="hidden" name="loc_kind" value="carried">
            <input type="hidden" name="loc_id" value="">
            <button type="submit" class="btn solid">Add coins</button>
          </form>
        </div>
      {/if}

      <div class="ov-section"><h4>Gems <span style="font-weight:400;text-transform:none;letter-spacing:0;color:var(--faint)">— manage existing stacks from the inventory box</span></h4>
        <form method="post" action="{data.coins_url_prefix}/gems/add" style="margin-top:8px" data-reset>
          <label class="f"><span class="lab">Value</span>
            <select name="value">
              <option value="10">10 gp</option>
              <option value="50">50 gp</option>
              <option value="100" selected>100 gp</option>
              <option value="500">500 gp</option>
              <option value="1000">1,000 gp</option>
            </select>
          </label>
          <label class="f"><span class="lab">or custom gp (overrides dropdown)</span><input type="number" name="value" min="1"></label>
          <label class="f"><span class="lab">Count</span><input type="number" name="count" min="1" value="1"></label>
          <label class="f"><span class="lab">Label (optional)</span><input type="text" name="label" placeholder="e.g. ruby"></label>
          <button class="btn solid" type="submit">+ Add gem</button>
        </form>
      </div>

      <div class="ov-section"><h4>Jewellery <span style="font-weight:400;text-transform:none;letter-spacing:0;color:var(--faint)">— manage existing pieces from the inventory box</span></h4>
        <form method="post" action="{data.coins_url_prefix}/jewellery/add" style="margin-top:8px" data-reset>
          <label class="f"><span class="lab">Value</span>
            <select name="mode">
              <option value="random">Random (3d6 × 100)</option>
              <option value="set">Set value</option>
            </select>
          </label>
          <label class="f"><span class="lab">gp (if set)</span><input type="number" name="value" min="1"></label>
          <label class="f"><span class="lab">Label (optional)</span><input type="text" name="label" placeholder="e.g. gold necklace"></label>
          <label class="f"><span class="lab">Damaged</span><input type="checkbox" name="damaged" value="true"></label>
          <button class="btn solid" type="submit">+ Add jewellery</button>
        </form>
      </div>
    </div>
  {/if}
</div>
