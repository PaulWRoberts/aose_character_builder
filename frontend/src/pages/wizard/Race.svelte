<script>
  import AbilitySummary from './AbilitySummary.svelte';
  import CardGrid from './CardGrid.svelte';
  let { data } = $props();
  const items = $derived(data.races.map((r) => ({
    ...r, enabled: !!r.meets_requirements, reason: r.select_reason || '',
  })));
</script>

<h2>Choose Race</h2>
<p class="muted">Click a card to read the full entry, then Select. Greyed-out races require ability scores you don't have.</p>

<AbilitySummary rows={data.ability_summary} />

<form method="post" action="/wizard/{data.draft_id}/race" class="step-form">
  <CardGrid {items} inputName="race_id" required>
    {#snippet card(race)}
      <div class="card-name">{race.name}</div>
      {#if race.requirements && Object.keys(race.requirements).length}
        <div class="card-detail">Requires: {Object.entries(race.requirements).map(([ab, v]) => `${ab} ${v}+`).join(', ')}</div>
      {/if}
      {#if race.ability_changes?.length}
        <div class="card-detail small">{race.ability_changes.map((ch) => `${ch.name} ${ch.delta > 0 ? '+' : ''}${ch.delta}`).join(', ')}</div>
      {/if}
      {#if race.infravision}
        <div class="card-detail">Infravision: {race.infravision}'</div>
      {/if}
    {/snippet}
  </CardGrid>
  <button type="submit" class="primary">Next: Class &rarr;</button>
</form>
