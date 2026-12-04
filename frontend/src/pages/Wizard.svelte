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
  import Overlay from '../components/Overlay.svelte';

  const STEPS = {
    rules: Rules, abilities: Abilities, race: Race, class: Class, adjust: Adjust,
    class_setup: ClassSetup, identity: Identity, equipment: Equipment, review: Review,
  };

  let { data } = $props();
  const Step = $derived(STEPS[data.current_step]);
  const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII'];
</script>

<svelte:head><title>New Character - AOSE Character Builder</title></svelte:head>

<div class="leafpage wizard-page">
  <header class="wiz-head">
    <div class="strip">
      <h1>New Character</h1>
      <span class="of">a record being written</span>
      {#if data.campaign_name}
        <span class="r"><span class="seal" aria-hidden="true"></span><span><strong>{data.campaign_name}</strong> · Optional rules and content are controlled by the GM.</span></span>
      {/if}
    </div>
    <ol class="wizard-steps" aria-label="Steps">
      {#each data.step_states as s, i (s.id)}
        <li class={s.state}>
          {#if s.state === 'done'}
            <a href="/wizard/{data.draft_id}/{s.id}" class="step-link">
              <span class="step-num">{ROMAN[i] ?? i + 1}</span>
              <span class="step-label">{s.label}</span>
            </a>
          {:else}
            <span class="tabface" aria-current={s.state === 'current' ? 'step' : undefined}>
              {#if s.state === 'locked'}<span class="seal" title="Locked by a roll"></span>{/if}
              <span class="step-num">{ROMAN[i] ?? i + 1}</span>
              <span class="step-label">{s.label}</span>
            </span>
          {/if}
        </li>
      {/each}
    </ol>
  </header>
  <section class="wiz-body">
    {#key data.current_step}<Step {data} />{/key}
  </section>
  <footer class="wiz-foot">
    <button type="button" class="mini danger" data-modal="modal-discard-draft"><span class="gem"></span>Cancel and discard draft</button>
  </footer>
</div>

<Overlay id="modal-discard-draft" label="Discard this draft">
  <div class="ov-head"><h3>Discard This Draft?</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <p>Everything chosen and rolled so far will be lost. This cannot be undone.</p>
    <form method="post" action="/wizard/{data.draft_id}/cancel" class="inline-form">
      <button type="button" class="gbtn" data-close><span class="gem"></span>Keep writing</button>
      <button type="submit" class="gbtn danger"><span class="gem"></span>Discard draft</button>
    </form>
  </div>
</Overlay>
