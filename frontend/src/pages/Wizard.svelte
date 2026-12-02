<script>
  // Character-creation wizard shell: breadcrumb + the current step + cancel.
  import Rules from './wizard/Rules.svelte';
  import Abilities from './wizard/Abilities.svelte';
  import Race from './wizard/Race.svelte';
  import Class from './wizard/Class.svelte';
  import Adjust from './wizard/Adjust.svelte';
  import ClassSetup from './wizard/ClassSetup.svelte';
  import Identity from './wizard/Identity.svelte';
  import Equipment from './wizard/Equipment.svelte';
  import Review from './wizard/Review.svelte';

  const STEPS = {
    rules: Rules, abilities: Abilities, race: Race, class: Class, adjust: Adjust,
    class_setup: ClassSetup, identity: Identity, equipment: Equipment, review: Review,
  };

  let { data } = $props();
  const Step = $derived(STEPS[data.current_step]);
</script>

<svelte:head><title>New Character - AOSE Character Builder</title></svelte:head>

<div class="wizard">
  <header class="wizard-header">
    <h1>New Character</h1>
    {#if data.campaign_name}
      <p><strong>{data.campaign_name}</strong> · Optional rules and content are controlled by the GM.</p>
    {/if}
    <ol class="wizard-steps">
      {#each data.step_states as s, i (s.id)}
        <li class={s.state}>
          {#if s.state === 'done'}
            <a href="/wizard/{data.draft_id}/{s.id}" class="step-link">
              <span class="step-num">{i + 1}</span>
              <span class="step-label">{s.label}</span>
            </a>
          {:else}
            <span class="step-num">{i + 1}</span>
            <span class="step-label">{s.label}</span>
          {/if}
        </li>
      {/each}
    </ol>
  </header>
  <section class="wizard-step">
    {#key data.current_step}<Step {data} />{/key}
  </section>
  <footer class="wizard-footer">
    <form method="post" action="/wizard/{data.draft_id}/cancel">
      <button type="submit" class="link-button">Cancel and discard draft</button>
    </form>
  </footer>
</div>
