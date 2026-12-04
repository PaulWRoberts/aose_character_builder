<script>
  // Per-recipient award breakdown (was the award_details macro).
  import { signed } from '../../lib/format.js';
  let { recipients } = $props();
  const has = (v) => v !== undefined;
</script>

{#each recipients as recipient, ri (ri)}
  {@const details = recipient.details}
  <section class="group award-recipient"><div class="bar">{recipient.name}</div><div class="gbody">
    {#if details.base_xp}<p>Base XP: <strong>{details.base_xp}</strong></p>{/if}
    {#if details.xp?.length}
      <table><caption>Experience after class division and bonuses</caption><thead><tr><th>Class</th><th>Before</th><th>Change</th><th>After</th></tr></thead><tbody>
        {#each details.xp as entry, i (i)}<tr><td>{entry.name || entry.class_id}</td><td>{entry.before}</td><td>{signed(entry.delta)}</td><td>{entry.after}</td></tr>{/each}
      </tbody></table>
    {/if}
    {#if details.hp}<p>HP: {details.hp.before} → {details.hp.after} ({signed(details.hp.delta)})</p>{/if}
    {#if details.coins && Object.keys(details.coins).length}
      <table><caption>Carried coins</caption><thead><tr><th>Denomination</th><th>Before</th><th>Change</th><th>After</th></tr></thead><tbody>
        {#each Object.entries(details.coins) as [denom, amount] (denom)}<tr><td>{denom.toUpperCase()}</td><td>{details.coin_values[denom].before}</td><td>{signed(amount)}</td><td>{details.coin_values[denom].after}</td></tr>{/each}
      </tbody></table>
    {/if}
    {#each (details.grants ?? []).filter((g) => g.bundles) as grant, i (i)}<p>{grant.quantity} bundles × {grant.bundle_count} per bundle = <strong>{grant.units} units</strong>.</p>{/each}
    {#if details.items?.length}
      <table><caption>Items and treasure</caption><thead><tr><th>Item</th><th>Before</th><th>Change</th><th>After</th></tr></thead><tbody>
        {#each details.items as item, i (i)}
          <tr><td>{item.name}
            {#if item.unidentified && item.disguise !== item.name}<span class="campaign-item-detail">Unidentified · player sees “{item.disguise}”</span>{/if}
            {#if has(item.value)}<span class="campaign-item-detail">{item.value} GP per piece{#if item.damaged} · damaged{/if}</span>{/if}
            {#if item.charges_remaining !== undefined && item.charges_remaining !== null}<span class="campaign-item-detail">Charges: {item.charges_remaining} / {item.charges_max}</span>{/if}
            {#if has(item.spell_ids)}<span class="campaign-item-detail">Spells: {item.spell_ids.join(', ')}</span>{/if}
            {#each item.extra_modifiers ?? [] as modifier, j (j)}<span class="campaign-item-detail">{modifier.target}: {modifier.op} {modifier.value}{#if modifier.condition} ({modifier.condition}){/if}</span>{/each}
            {#if item.instance_id}<small class="instance-id">{item.instance_id}</small>{/if}</td><td>{item.before_count}</td><td>{signed(item.delta)}</td><td>{item.after_count}</td></tr>
        {/each}
      </tbody></table>
    {/if}
    {#if details.encumbrance}<p class="campaign-meta">Carried weight: {details.encumbrance.before} → {details.encumbrance.after} cn. Movement: {details.encumbrance.movement_before} → {details.encumbrance.movement_after}.</p>{/if}
  </div></section>
{/each}
