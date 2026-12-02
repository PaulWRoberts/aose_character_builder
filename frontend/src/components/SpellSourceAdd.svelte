<script>
  // Add-spell-document form (was spell_source_add.js): stage spells (with
  // charges) and emit one hidden spell_ids input per charge. Kind/caster/list
  // pick the pool; changing any of them clears the staged picks. The server
  // re-validates everything. Remounted per data refresh by the parent.
  let { options, action } = $props();

  const MAX_SCROLL_SPELLS = 7;
  // svelte-ignore state_referenced_locally
  let kind = $state(options.advanced ? 'spellbook' : 'scroll');
  let casterPick = $state('arcane');
  // svelte-ignore state_referenced_locally
  let listId = $state(options.arcane_lists[0]?.list_id ?? '');
  let qty = $state(1);
  let staged = $state([]);
  let pickId = $state('');

  const isBook = $derived(kind === 'spellbook');
  const caster = $derived(isBook ? 'arcane' : casterPick);
  const allSpells = $derived([
    ...options.arcane_lists.flatMap((g) => g.spells.map((s) => ({ ...s, caster: 'arcane', list: g.list_id }))),
    ...options.divine_spells.map((s) => ({ ...s, caster: 'divine', list: '' })),
  ]);
  const visible = (s) => s.caster === caster && (!isBook || s.list === listId);
  const pick = $derived(allSpells.some((s) => s.id === pickId && visible(s))
    ? pickId : (allSpells.find(visible)?.id ?? ''));
  const total = $derived(staged.reduce((t, it) => t + it.n, 0));

  function reset() { staged = []; pickId = ''; }
  function add() {
    const spell = allSpells.find((s) => s.id === pick && visible(s));
    if (!spell) return;
    const label = `${spell.name} (L${spell.level})`;
    let n = Math.max(1, parseInt(qty, 10) || 1);
    if (isBook) {
      if (staged.some((it) => it.id === spell.id)) return;
      staged = [...staged, { id: spell.id, label, n: 1 }];
      return;
    }
    const room = MAX_SCROLL_SPELLS - total;
    if (room <= 0) return;
    n = Math.min(n, room);
    const existing = staged.find((it) => it.id === spell.id);
    staged = existing
      ? staged.map((it) => (it === existing ? { ...it, n: it.n + n } : it))
      : [...staged, { id: spell.id, label, n }];
  }
</script>

<form method="post" {action} id="spell-source-add-form">
  <label class="f"><span class="lab">Type</span>
    <select name="kind" id="ss-kind" bind:value={kind} onchange={reset}>
      {#if options.advanced}<option value="spellbook">Spell Book (arcane)</option>{/if}
      <option value="scroll">Spell Scroll</option>
    </select>
  </label>
  <label class="f"><span class="lab">Magic</span>
    <select name="caster_type" id="ss-caster-type" value={caster} disabled={isBook}
            onchange={(e) => { casterPick = e.currentTarget.value; reset(); }}>
      <option value="arcane">Arcane</option>
      <option value="divine">Divine</option>
    </select>
  </label>
  <label id="ss-list-label" class="f" style:display={isBook ? '' : 'none'}><span class="lab">Spell list</span>
    <select name="list_id" id="ss-list" bind:value={listId} disabled={!isBook} onchange={reset}>
      {#each options.arcane_lists as grp (grp.list_id)}<option value={grp.list_id}>{grp.label}</option>{/each}
    </select>
  </label>
  <label id="ss-language-label" class="f" style:display={!isBook && caster === 'divine' ? '' : 'none'}><span class="lab">Language</span>
    <select name="language" id="ss-language">
      {#each options.languages as l (l.id)}<option value={l.id}>{l.name}</option>{/each}
    </select>
  </label>
  <label class="f"><span class="lab">Name (optional)</span>
    <input type="text" name="name" placeholder="e.g. Rival's grimoire">
  </label>
  <div class="f"><span class="lab">Add spells<span id="ss-spell-cap" class="hint" style="font-weight:400;text-transform:none;letter-spacing:0" style:display={isBook ? 'none' : ''}> — a scroll holds up to 7 charges</span></span>
    <div class="inline-form">
      <select id="ss-spell-pick" value={pick} onchange={(e) => { pickId = e.currentTarget.value; }}>
        {#each allSpells as s (`${s.caster}:${s.list}:${s.id}`)}
          <option value={s.id} data-caster={s.caster} data-list={s.list} data-label="{s.name} (L{s.level})" hidden={!visible(s)}>{s.name} (L{s.level})</option>
        {/each}
      </select>
      <input type="number" id="ss-spell-qty" bind:value={qty} min="1" max="7" style="width:56px" style:display={isBook ? 'none' : ''}>
      <button type="button" class="btn" id="ss-add-spell" onclick={add}>Add</button>
    </div>
  </div>
  <ul id="ss-staged" style="list-style:none;padding:0;margin:6px 0">
    {#each staged as it, idx (it.id)}
      <li>{it.label}{it.n > 1 ? `  ×${it.n}` : ''}  <button type="button" class="btn link"
        onclick={() => { staged = staged.filter((_, i) => i !== idx); }}>remove</button></li>
    {/each}
  </ul>
  <div id="ss-hidden">
    {#each staged as it (it.id)}
      {#each { length: it.n } as _, i (i)}<input type="hidden" name="spell_ids" value={it.id}>{/each}
    {/each}
  </div>
  <button class="btn solid" type="submit" id="ss-submit" disabled={staged.length === 0}>Add to inventory</button>
</form>
