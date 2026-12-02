<script>
  import AbilitySummary from './AbilitySummary.svelte';
  import CardGrid from './CardGrid.svelte';
  let { data } = $props();
  const items = $derived(data.classes.map((c) => ({
    ...c, enabled: !!c.available, reason: c.select_reason || '',
  })));
</script>

<h2>{#if data.race_as_class_mode}Choose Class &amp; Race{:else}Choose Class{/if}</h2>
{#if data.race_as_class_mode}
  <p class="muted">Race-as-Class mode is active &mdash; demihumans are full classes.
     Picking one (e.g. <em>Dwarf</em>) sets both class and race in one step.</p>
{:else}
  <p class="muted">Filtered by your race ({data.race_name}) and ability scores. Click a card to read the entry, then Select.</p>
{/if}

{#if data.multiclass_enabled}
  <p class="hint">Multi-classing is on: pick up to {data.max_classes} classes. The character
     tracks XP and level separately per class and uses the best benefits of each.
     Picking a single class is still fine.</p>
{/if}

<AbilitySummary rows={data.ability_summary} />

<form method="post" action="/wizard/{data.draft_id}/class" class="step-form">
  <CardGrid {items} inputName="class_id" multi={!!data.multiclass_enabled} cap={data.max_classes}
            required={!data.multiclass_enabled}>
    {#snippet card(cls)}
      <div class="card-name">
        {cls.name}
        {#if cls.race_locked}
          <span class="rule-pending" title="Race-as-class entry — selecting this also locks your race.">demihuman</span>
        {/if}
      </div>
      <div class="card-detail">HD: {cls.hit_die}</div>
      <div class="card-detail">Prime: {cls.prime_requisites.join(', ')}</div>
      {#if cls.level_cap}
        <div class="card-detail">{data.race_name} max level: {cls.level_cap}</div>
      {/if}
    {/snippet}
  </CardGrid>
  <button type="submit" class="primary">Next: Adjustments &rarr;</button>
</form>
