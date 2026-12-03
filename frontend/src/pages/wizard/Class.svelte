<script>
  import AbilitySummary from './AbilitySummary.svelte';
  import SelectOne from './SelectOne.svelte';
  let { data } = $props();
  let picked = $state(data.classes.filter((c) => c.selected).length);
  const items = $derived(data.classes.map((c) => ({
    ...c, enabled: !!c.available, reason: c.select_reason || '',
  })));
</script>

<h2>{#if data.race_as_class_mode}Choose Class &amp; Race{:else}Choose Class{/if}</h2>
{#if data.race_as_class_mode}
  <p class="muted">Race-as-Class mode is active &mdash; demihumans are full classes.
     Picking one (e.g. <em>Dwarf</em>) sets both class and race in one step.</p>
{:else}
  <p class="muted">Filtered by your race ({data.race_name}) and ability scores. Highlight a class to read its entry.</p>
{/if}

{#if data.multiclass_enabled}
  <p class="hint">Multi-classing is on: pick up to {data.max_classes} classes. The character
     tracks XP and level separately per class and uses the best benefits of each.
     Picking a single class is still fine.</p>
{/if}

<AbilitySummary rows={data.ability_summary} />

<form method="post" action="/wizard/{data.draft_id}/class" class="step-form">
  <SelectOne {items} inputName="class_id" multi={!!data.multiclass_enabled} cap={data.max_classes}
             required={!data.multiclass_enabled} label={data.multiclass_enabled ? 'Select classes' : 'Select one class'}
             bind:count={picked}>
    {#snippet sub(cls)}HD {cls.hit_die}{#if cls.race_locked} · demihuman{/if}{/snippet}
    {#snippet facts(cls)}
      {#if cls.race_locked}
        <span class="rule-pending" title="Race-as-class entry — selecting this also locks your race.">demihuman — sets your race too</span>
      {/if}
      <span class="card-detail">HD: {cls.hit_die}</span>
      <span class="card-detail">Prime: {cls.prime_requisites.join(', ')}</span>
      {#if cls.level_cap}<span class="card-detail">{data.race_name} max level: {cls.level_cap}</span>{/if}
    {/snippet}
  </SelectOne>
  <div class="form-actions"><button type="submit" class="gbtn" disabled={picked === 0}><span class="gem"></span>Next: Adjustments ☞</button></div>
</form>
