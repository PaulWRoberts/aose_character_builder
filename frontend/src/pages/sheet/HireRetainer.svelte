<script>
  // "+ Hire a retainer…" (was the companions.js hire filter). The race filters
  // the class list and caps the level. Remounted on every data refresh by the
  // parent, so a finished hire starts from a clean, closed form like a reload.
  let { sheet, base, bare = false } = $props();

  // svelte-ignore state_referenced_locally
  const raceOptions = sheet.retainer_race_options ?? [];
  let raceId = $state(raceOptions[0]?.id ?? '');
  let classPick = $state('');
  let level = $state(1);
  let open = $state(false);

  const race = $derived(raceOptions.find((r) => r.id === raceId) ?? null);
  const classes = $derived((sheet.retainer_class_options ?? [])
    .filter((c) => !race || !race.allowed?.length || race.allowed.includes(c.id)));
  const classId = $derived(classes.some((c) => c.id === classPick) ? classPick : (classes[0]?.id ?? ''));
  const cap = $derived(race?.caps?.[classId] ?? null);
  const levelValue = $derived(cap && level > cap ? cap : level);
  // a class may restrict alignment (a paladin is lawful): offer only what it allows
  const ALIGN = { law: 'Lawful', neutral: 'Neutral', chaos: 'Chaotic' };
  let alignPick = $state('neutral');
  const aligns = $derived((sheet.retainer_class_options ?? []).find((c) => c.id === classId)?.alignments
    ?? ['law', 'neutral', 'chaos']);
  const alignment = $derived(aligns.includes(alignPick) ? alignPick : aligns[0]);
</script>

{#snippet hireForm()}
  <form method="post" action="{base}/retainer/add" class="retainer-add-expanded">
    <input type="text" name="name" placeholder="name" required>
    <select name="class_id" value={classId} onchange={(e) => { classPick = e.currentTarget.value; }}>
      {#each classes as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
    </select>
    <label class="ctl-label">Level <input type="number" name="level" value={levelValue} min="1" max={cap ?? undefined}
      oninput={(e) => { level = parseInt(e.currentTarget.value, 10) || 1; }} style="width:3rem"></label>
    {#if raceOptions.length}
      <select name="race_id" class="ret-race-sel" bind:value={raceId}>
        {#each raceOptions as ro (ro.id)}
          <option value={ro.id} data-allowed={(ro.allowed ?? []).join(',')}
            data-caps={Object.entries(ro.caps ?? {}).map(([cid, c]) => `${cid}:${c}`).join(',')}>{ro.name}</option>
        {/each}
      </select>
    {/if}
    <select name="alignment" value={alignment} aria-label="Alignment"
            onchange={(e) => { alignPick = e.currentTarget.value; }}>
      {#each aligns as a (a)}<option value={a}>{ALIGN[a] ?? a}</option>{/each}
    </select>
    <button class={bare ? 'gbtn' : 'btn solid'} type="submit">{#if bare}<span class="gem"></span>{/if}Hire</button>
    {#if !bare}<button class="btn" type="button" onclick={() => { open = false; }}>Cancel</button>{/if}
  </form>
{/snippet}

{#if bare}
  {@render hireForm()}
{:else}
<details class="retainer-add-wrap" bind:open>
  <summary class="retainer-add-trigger">+ Hire a retainer…</summary>
  {@render hireForm()}
</details>
{/if}
