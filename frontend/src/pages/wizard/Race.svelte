<script>
  import AbilitySummary from './AbilitySummary.svelte';
  import SelectOne from './SelectOne.svelte';
  let { data } = $props();
  let picked = $state(data.races.some((r) => r.selected) ? 1 : 0);
  const items = $derived(data.races.map((r) => ({
    ...r, enabled: !!r.meets_requirements, reason: r.select_reason || '',
  })));
</script>

<h2>Choose Race</h2>
<p class="muted">Highlight a race to read its entry. Struck-through races need ability scores you don't have.</p>

<AbilitySummary rows={data.ability_summary} />

<form method="post" action="/wizard/{data.draft_id}/race" class="step-form">
  <SelectOne {items} inputName="race_id" required label="Select one race" bind:count={picked}>
    {#snippet sub(race)}{#if race.infravision}infravision {race.infravision}′{/if}{/snippet}
    {#snippet facts(race)}
      {#if race.requirements && Object.keys(race.requirements).length}
        <span class="card-detail">Requires: {Object.entries(race.requirements).map(([ab, v]) => `${ab} ${v}+`).join(', ')}</span>
      {/if}
      {#if race.ability_changes?.length}
        <span class="card-detail small">{race.ability_changes.map((ch) => `${ch.name} ${ch.delta > 0 ? '+' : ''}${ch.delta}`).join(', ')}</span>
      {/if}
      {#if race.infravision}<span class="card-detail">Infravision: {race.infravision}'</span>{/if}
    {/snippet}
  </SelectOne>
  <div class="form-actions"><button type="submit" class="gbtn" disabled={picked === 0}><span class="gem"></span>Next: Class ☞</button></div>
</form>
