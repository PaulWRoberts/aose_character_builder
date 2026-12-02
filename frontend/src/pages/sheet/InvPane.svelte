<script>
  // One top-level inventory as a collapsible pane (was _inv_pane.html).
  // Equipped · Coins · <bucket_label>. `prefix` is the modal id-prefix for loose
  // rows; `open` opens the pane initially (the user's toggle then sticks).
  import { signed, title } from '../../lib/format.js';

  let { group, prefix, open = false, manageTreasure = true } = $props();

  const caps = $derived(group.caps);
  const nItems = $derived(group.loose.length + group.equipped_attacks.length
    + group.equipped_worn.length + group.equipped_magic.length + group.containers.length);
  const eqPrefix = $derived(
    group.kind === 'carried' ? 'equipped'
      : group.kind === 'retainer' ? `retainer-${group.id}-eq`
        : group.kind === 'animal' ? `animal-${group.id}-eq` : '');
  const hasBucket = $derived(group.loose.length || group.containers.length || group.ammo.length
    || group.spell_sources.length || group.magic_items.length || group.enchanted.length
    || group.treasure_gems.length || group.treasure_jewellery.length);
  const coinClickable = $derived(manageTreasure && group.kind !== 'retainer');
  const has = (v) => v !== undefined && v !== null;
</script>

<details class="inv-pane" {open} data-pane-kind={group.kind}>
  <summary class="inv-pane-head">
    <span class="inv-pane-name">{group.label}</span>
    <span class="tag faint">{group.kind}</span>
    <span class="inv-pane-summary">
      {nItems} item{nItems === 1 ? '' : 's'}{#if group.coins.length} · {group.coins.map((c) => `${c.count}${c.denom}`).join('/')}{/if}
    </span>
  </summary>
  <div class="inv-pane-body">
    {#if caps.has_equipped && (group.equipped_attacks.length || group.equipped_worn.length || group.equipped_magic.length)}
      <div class="subhead">Equipped</div>
      <ul class="inv-list">
        {#each group.equipped_attacks as atk, i (i)}
          {@const click = atk.manageable_item_id && eqPrefix}
          <li class={click ? 'clickable' : undefined}
              data-modal={click ? `modal-item-${eqPrefix}-${atk.manageable_item_id}` : undefined}>
            <span>{atk.name}{#if atk.count > 1} ×{atk.count}{/if}
              {#if atk.specialised}<span class="tag">spec</span>{/if}
              {#if !atk.proficient}<span class="tag faint">non-prof</span>{/if}
              {#if atk.unloaded}<span class="tag stamp">Unloaded</span>{:else if atk.loaded_ammo_name}<span class="tag faint">{atk.loaded_ammo_name}</span>{/if}
              {#if atk.hand === 'main'}<span class="tag faint">primary −2</span>{:else if atk.hand === 'off'}<span class="tag faint">off-hand −4</span>{/if}
            </span>
            <span class="st">{signed(atk.to_hit_ascending)} · {atk.damage} · {#if atk.range_ft}{atk.range_ft[0]}/{atk.range_ft[1]}/{atk.range_ft[2]}′{:else}—{/if}</span>
          </li>
        {/each}
        {#each group.equipped_worn as e, i (i)}
          {@const click = e.item_id && eqPrefix}
          <li class={click ? 'clickable' : undefined}
              data-modal={click ? `modal-item-${eqPrefix}-${e.item_id}` : undefined}>
            <span>{e.item_name}</span><span class="st">{title(e.slot)}</span>
          </li>
        {/each}
        {#each group.equipped_magic as mi (mi.instance_id)}
          <li class="clickable" data-modal="modal-magic-{mi.instance_id}">
            <span>{mi.name} <span class="tag stamp">magic</span></span>
            <span class="st">{mi.modifier_summary.join(', ')}</span>
          </li>
        {/each}
      </ul>
    {/if}

    {#if group.coins.length}
      <div class="subhead">Coins</div>
      <ul class="inv-list">
        {#each group.coins as c (c.denom)}
          <li class={coinClickable ? 'clickable' : undefined}
              data-modal={coinClickable ? `modal-coin-${group.kind}-${group.id || ''}-${c.denom}` : undefined}>
            <span>{c.count} {c.denom}<span class="tag faint">coin</span></span>
            <span class="q">{group.kind === 'stashed' ? '—' : `${c.count} cn`}</span>
          </li>
        {/each}
      </ul>
    {/if}

    {#if hasBucket}
      <div class="subhead">{caps.bucket_label}</div>
      <ul class="inv-list">
        {#each group.loose as row, i (row.instance_id || row.id || i)}
          <li class="clickable" data-modal="modal-item-{prefix}-{row.instance_id || row.id}">
            <span>{row.name}{#if row.count > 1} ×{row.count}{/if}</span>
            <span class="q">{#if caps.bucket_label === 'Stowed'}—{:else if has(row.weight_cn)}{row.weight_cn} cn{/if}</span>
          </li>
        {/each}

        {#each group.containers as c (c.instance_id)}
          <li>
            <span class="clickable" data-modal="modal-container-{c.instance_id}">
              <strong>{c.name}</strong>
              <span class={['capacity-badge', c.capacity_cn && c.used_cn >= c.capacity_cn && 'capacity-full', 'muted small']}>{c.used_cn}/{c.capacity_cn ? c.capacity_cn : '∞'} cn</span>
            </span>
            <span class="q inv-container-manage clickable" data-modal="modal-container-{c.instance_id}" title="Manage container">⚙</span>
          </li>
          {#each c.contents as row, i (row.instance_id || row.id || i)}
            <li class="clickable" data-modal="modal-item-container-{c.instance_id}-{row.instance_id || row.id}">
              <span><span class="indent">↳</span> {row.name}{#if row.count > 1} ×{row.count}{/if}</span>
              <span class="q">{#if has(row.weight_cn)}{row.weight_cn} cn{/if}</span>
            </li>
          {/each}
          {#each c.stowed_coins as row (row.denom)}
            <li class="clickable" data-modal="modal-coin-container-{c.instance_id}-{row.denom}"><span><span class="indent">↳</span> {row.count} {row.denom}</span></li>
          {/each}
          {#each c.stowed_gems as row (row.instance_id)}
            <li class="clickable" data-modal="modal-gem-{row.instance_id}">
              <span><span class="indent">↳</span> {row.label || 'Gem'}{#if row.count > 1} ×{row.count}{/if}</span>
              <span class="st muted">{row.stack_value} gp</span>
            </li>
          {/each}
          {#each c.stowed_jewellery as row (row.instance_id)}
            <li class="clickable" data-modal="modal-jewel-{row.instance_id}">
              <span><span class="indent">↳</span> {row.label || 'Jewellery'}</span>
              <span class="st muted">{row.effective_value} gp</span>
            </li>
          {/each}
          {#each c.stowed_magic as mi (mi.instance_id)}
            <li class="clickable" data-modal="modal-magic-{mi.instance_id}">
              <span><span class="indent">↳</span> {mi.name} <span class="tag stamp">magic</span></span>
            </li>
          {/each}
          {#each c.stowed_enchanted as mi (mi.instance_id)}
            <li class="clickable" data-modal="modal-magic-{mi.instance_id}">
              <span><span class="indent">↳</span> {mi.name} <span class="tag stamp">enchanted</span></span>
            </li>
          {/each}
          {#each c.stowed_ammo as a (a.instance_id)}
            <li class="clickable" data-modal="modal-ammo-{a.instance_id}">
              <span><span class="indent">↳</span> {a.name} ×{a.count}</span>
            </li>
          {/each}
          {#each c.stowed_spell_sources as src (src.instance_id)}
            <li class="clickable" data-modal="modal-source-{src.instance_id}">
              <span><span class="indent">↳</span> {src.name}<span class="tag">{src.kind}</span></span>
            </li>
          {/each}
        {/each}

        {#each group.magic_items as mi (mi.instance_id)}
          <li class="clickable" data-modal="modal-magic-{mi.instance_id}">
            <span>{mi.name} <span class="tag stamp">magic</span></span>
            <span class="st">{mi.modifier_summary.join(', ')}</span>
          </li>
        {/each}
        {#each group.enchanted as mi (mi.instance_id)}
          <li class="clickable" data-modal="modal-magic-{mi.instance_id}">
            <span>{mi.name} <span class="tag stamp">enchanted</span></span>
            <span class="st">{mi.modifier_summary.join(', ')}</span>
          </li>
        {/each}
        {#each group.spell_sources as src (src.instance_id)}
          <li class="clickable" data-modal="modal-source-{src.instance_id}">
            <span>{src.name}<span class="tag">{src.kind}</span></span>
            <span class="q">{src.kind === 'scroll' ? '1' : ''} cn</span>
          </li>
        {/each}
        {#each group.ammo as a (a.instance_id)}
          <li class="clickable" data-modal="modal-ammo-{a.instance_id}">
            <span>{a.name}{#if a.magic}<span class="tag stamp">magic</span>{/if}</span>
            <span class="q">× {a.count}</span>
          </li>
        {/each}
        {#each group.treasure_gems as g (g.instance_id)}
          <li class={manageTreasure ? 'clickable' : undefined}
              data-modal={manageTreasure ? `modal-gem-${g.instance_id}` : undefined}>
            <span>{g.label ? g.label : `${g.value} gp gem`} × {g.count}<span class="tag faint">gem · {g.stack_value} gp</span></span>
            <span class="q">{g.count} cn</span>
          </li>
        {/each}
        {#each group.treasure_jewellery as j (j.instance_id)}
          <li class={manageTreasure ? 'clickable' : undefined}
              data-modal={manageTreasure ? `modal-jewel-${j.instance_id}` : undefined}>
            <span>{j.label ? j.label : 'jewellery'}<span class="tag faint">jewel · {j.effective_value} gp</span></span>
            <span class="q">10 cn</span>
          </li>
        {/each}
      </ul>
    {/if}
  </div>
</details>
