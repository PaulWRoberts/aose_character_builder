<script>
  import RulesetFields from '../../components/RulesetFields.svelte';
  let { data } = $props();
</script>

<h2>Optional Rules</h2>
<p class="muted">
  These choices set how the rest of the wizard runs for this character.
  Defaults come from your global <a href="/settings">/settings</a>, but you
  can adjust any of them here per-character.
</p>
<p class="muted small">
  Changing the ability-score method or the race/class mode will re-roll abilities
  and clear later choices.  Other changes only clear narrowly-affected steps.
</p>

<form method="post" action="/wizard/{data.draft_id}/rules" class="settings-form step-form">
  <RulesetFields {data} />
  <div class="form-actions">
    <button type="submit" class="primary">
      {#if data.draft.abilities !== undefined}Save Rules &rarr;{:else}Continue: Roll Abilities &rarr;{/if}
    </button>
  </div>
</form>
