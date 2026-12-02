<script>
  import RulesetFields from '../components/RulesetFields.svelte';
  let { data } = $props();
</script>

<svelte:head><title>Settings - AOSE Character Builder</title></svelte:head>

<section class="panel">
  <div class="panel-header">
    <h1>Ruleset Settings</h1>
    <a href="/" class="button">Back</a>
  </div>

  <p class="muted settings-intro">
    These choices are defaults for independent characters and new campaign
    setup. Campaign characters use their GM's rules instead. Later edits
    here never alter existing characters or campaign policy.
  </p>

  {#if data.saved}
    <div class="flash flash-success">Settings saved.</div>
  {/if}

  <form method="post" action="/settings" class="settings-form">
    <RulesetFields {data} />
    <div class="form-actions">
      <button type="submit" class="button primary">Save Settings</button>
      <a href="/" class="button">Cancel</a>
    </div>
  </form>
</section>
