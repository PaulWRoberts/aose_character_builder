<script>
  // Rules of the Table: the default ruleset for new independent characters
  // and new campaign setup. One sheet, the shared RulesetFields, ink checkboxes.
  import RulesetFields from '../components/RulesetFields.svelte';
  let { data } = $props();
</script>

<svelte:head><title>Settings - AOSE Character Builder</title></svelte:head>

<section class="leafpage rules-page">
  <div class="strip">
    <h1>Rules of the Table</h1>
    <span class="of">Ruleset Settings</span>
    <span class="r"><a href="/" class="mini"><span class="gem"></span>Back</a></span>
  </div>

  <p class="muted settings-intro">
    These choices are defaults for independent characters and new campaign
    setup. Campaign characters use their GM's rules instead. Later edits
    here never alter existing characters or campaign policy.
  </p>

  {#if data.saved}
    <p class="flash-slip flash flash-success">Settings saved.</p>
  {/if}

  <form method="post" action="/settings" class="settings-form">
    <RulesetFields {data} />
    <div class="form-actions">
      <button type="submit" class="gbtn"><span class="gem"></span>Save Settings</button>
      <a href="/" class="mini"><span class="gem"></span>Cancel</a>
    </div>
  </form>
</section>
