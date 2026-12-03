<script>
  // Name · alignment · secondary skill · languages (was identity.html).
  // Each choice is saved as it is made (savePicks), so rolling the skill —
  // which refreshes the page — or leaving and coming back keeps it.
  import { savePicks } from '../../lib/state.svelte.js';
  let { data } = $props();
  const d = $derived(data);
  const slots = $derived(d.language_slots ?? 0);
  let name = $derived(d.draft.name ?? '');
  let langs = $derived([...(d.chosen_languages ?? [])]);
  let alignment = $derived(d.draft.alignment ?? '');
  let skillChoice = $derived(d.skill_choice ?? '');
  const remember = (picks) => savePicks(`/wizard/${d.draft_id}/picks/identity`, picks);
  function toggleLang(id, on) {
    langs = on ? [...langs, id] : langs.filter((x) => x !== id);
    remember({ language: langs });
  }
  const ready = $derived(!!name.trim() && !!alignment && (!d.show_skill || !!d.skill_rolled));
  const current = $derived(d.current_skills ?? []);
  const skillRolls = $derived(d.skill_rolls ?? []);
  const keptSoFar = $derived(skillRolls.filter((r) => r.status === 'kept').length);
  const d100 = (v) => (v === 100 ? '00' : String(v).padStart(2, '0'));
</script>

<h2>Identity &amp; Background</h2>

<form method="post" action="/wizard/{d.draft_id}/identity" class="step-form">
  <label class="wfield">
    <span>Character Name</span>
    <!-- svelte-ignore a11y_autofocus -->
    <input type="text" name="name" required value={name} autofocus
           oninput={(e) => { name = e.currentTarget.value; }}
           onchange={() => remember({ name })}>
  </label>

  <fieldset class="wfield">
    <legend>Alignment</legend>
    <div class="radio-stack">
      {#each d.alignments as a (a.id)}
        <label class={['radio-card', alignment === a.id && 'selected']}>
          <input type="radio" name="alignment" value={a.id} required checked={alignment === a.id}
                 onchange={() => { alignment = a.id; remember({ alignment }); }}>
          <span class="radio-label">{a.label}</span>
        </label>
      {/each}
    </div>
  </fieldset>

  {#if d.show_skill}
    <fieldset class="wfield">
      <legend>Secondary Skill</legend>
      {#if skillRolls.length}
        <ol class="skill-rolls">
          {#each skillRolls as r, i (i)}
            <li class={['skill-roll', r.status]}>
              <span class="skill-d100">{d100(r.value)}</span>
              {#if r.status === 'reroll'}<s>{r.name}</s>
                <span class="muted small">&mdash; {r.name === skillRolls[0].name ? 'roll again' : 'already have it, roll again'}</span>
              {:else if r.status === 'roll_twice'}<strong>{r.name}</strong>
                <span class="muted small">&mdash; roll twice more</span>
              {:else}<strong>{r.name}</strong>{/if}
            </li>
          {/each}
        </ol>
      {/if}
      {#if !d.skill_rolled && !d.skill_rolling}
        <p class="muted">A humble trade from before adventuring — roll for it.</p>
        <button type="submit" formaction="/wizard/{d.draft_id}/identity/skill-roll" formnovalidate>Roll skill</button>
      {:else if d.skill_rolling}
        <button type="submit" class="primary" formaction="/wizard/{d.draft_id}/identity/skill-roll" formnovalidate>Roll {keptSoFar === 0 ? 'first' : 'second'} skill</button>
      {:else if d.skill_locked}
        <p class="muted">A humble trade rolled at character creation (Strict Mode — locked).</p>
        {#if !skillRolls.length}<p style="margin:0">{current.length ? current.join(', ') : '—'}</p>{/if}
      {:else}
        <p class="muted">A humble trade from before adventuring — re-roll, or choose one instead.</p>
        {#if !skillRolls.length}
          <p style="margin:0 0 6px"><strong>Rolled:</strong>
             {current.length ? current.join(', ') : '—'}</p>
        {/if}
        <div class="skill-row">
          <label class="wfield">
            <span>Or choose a skill</span>
            <select name="secondary_skill" value={skillChoice}
                    onchange={(e) => { skillChoice = e.currentTarget.value; remember({ secondary_skill: skillChoice }); }}>
              <option value="">— keep rolled —</option>
              {#each d.skills as s (s)}<option value={s}>{s}</option>{/each}
            </select>
          </label>
          <button type="submit" formaction="/wizard/{d.draft_id}/identity/skill-roll" formnovalidate>Re-roll skill</button>
        </div>
      {/if}
    </fieldset>
  {/if}

  <fieldset class="wfield">
    <legend>Languages</legend>
    <p class="muted small">Native: {(d.native_languages ?? []).join(', ')}</p>
    {#if d.alignment_language}
      <p class="muted small">Alignment tongue: {d.alignment_language}</p>
    {/if}
    {#if d.granted_languages?.length}
      <p class="muted small">Granted: {d.granted_languages.join(', ')}</p>
    {/if}
    {#if d.broken_speech}
      <p class="muted small">Your character speaks only in broken sentences (INT 3) — no additional languages.</p>
    {/if}
    {#if slots > 0}
      <p class="muted small">You may choose up to {slots} additional language(s). Choosing fewer is allowed.</p>
      <div class="checkbox-stack" data-language-slots={slots}>
        {#each d.language_options as lang (lang.id)}
          {@const on = langs.includes(lang.id)}
          <label class="checkbox-row">
            <input type="checkbox" name="language" value={lang.id} checked={on}
                   disabled={!on && langs.length >= slots}
                   onchange={(e) => toggleLang(lang.id, e.currentTarget.checked)}>
            <span>{lang.name}</span>
          </label>
        {/each}
      </div>
    {/if}
  </fieldset>

  <button type="submit" class="primary" disabled={!ready}>Next: Equipment &rarr;</button>
</form>
