<script>
  // Sheet II · Particulars: special abilities, innate daily powers, tongues,
  // trade & arms; the sketch frame and the notes.
  import { payload } from '../../lib/overlay.svelte.js';
  import { capitalize, md } from '../../lib/format.js';
  import ScrollArea from '../../components/sheaf/ScrollArea.svelte';
  import Ribbon from '../../components/sheaf/Ribbon.svelte';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  // the face drops creation-time referee options (data flag; print keeps them),
  // and names every source inline so a race's and a class's "Combat" read apart
  const features = $derived([
    ...sheet.race_features.map((f) => ({ f, src: f.source.replace(/^Race: /, '') })),
    ...sheet.class_features.map((f) => ({ f, src: f.source.replace(/^Class: /, '') })),
  ].filter(({ f }) => !f.referee_option).map(({ f, src }) => {
    // "(Optional Rule)" moves from the name into the inline source, like C5's
    // "Staves · optional rule"; the modal keeps the full rules title
    const opt = /\s*\(optional rule\)\s*$/i;
    return opt.test(f.name)
      ? { f, src, name: f.name.replace(opt, ''), note: ' · optional rule' }
      : { f, src, name: f.name, note: '' };
  }));
  const profs = $derived(sheet.weapon_proficiency_active && sheet.proficiencies?.weapons.length ? sheet.proficiencies : null);
  const innate = $derived(sheet.innate_abilities);
</script>

<div class="strip"><h1>Particulars</h1><span class="of">of <b>{sheet.name}</b></span>
  <span class="r"><span class="hint">{sheet.race_as_class ? '' : `${sheet.race_name} · `}{sheet.class_summary}</span></span></div>
<div class="cols2">
  <div class="fcol">
    <Ribbon text="Special Abilities" />
    <ScrollArea style="flex:1" label="Special abilities">
      <ul class="lines abil-list">
        {#each features as { f, src, name, note }, i (i)}
          <li data-modal="modal-feature" data-title={f.name} data-text={md(f.text)} data-spell={f.spell_detail ? '1' : undefined}
              {@attach payload({ title: f.name, text: md(f.text), spellDetail: f.spell_detail ?? null })}>
            {name} <em class="src">{src.toLowerCase()}{note}</em>
          </li>
        {:else}
          <li class="empty">none</li>
        {/each}
      </ul>
    </ScrollArea>

    {#if innate.length}
      <Ribbon text="Innate · Daily" style="margin-top:10px" />
      <ScrollArea style="flex:none;height:{Math.min(innate.length, 3) * 31 + 2}px" fill={false} label="Innate abilities">
        <ul class="lines innate-list">
          {#each innate as ab (ab.id)}
            <li data-modal="modal-innate-{ab.id}" class={ab.remaining === 0 ? 'spent' : undefined}>
              <span class="pips">{#each { length: ab.remaining } as _, i (i)}<i class="pip on"></i>{/each}{#each { length: ab.used } as _, i (i)}<i class="pip"></i>{/each}</span>
              {ab.name} <em>{ab.source.toLowerCase()} · {ab.max_uses}/day</em>
              <span class={['tag', ab.remaining > 0 && 'r']}>{ab.remaining > 0 ? 'READY' : 'SPENT'}</span>
            </li>
          {/each}
        </ul>
      </ScrollArea>
    {/if}

    <Ribbon text={profs ? 'Tongues, Trade & Arms' : 'Tongues & Trade'} style="margin-top:10px" />
    <div class="tongues">
      <div class="f"><span class="k">Languages:</span><span class="v">{sheet.languages.length ? sheet.languages.join(', ') : '—'}</span></div>
      <div class="f"><span class="k">Literacy:</span><span class="v">{capitalize(sheet.literacy)}{#if sheet.broken_speech} <i class="over">· speaks only in broken sentences</i>{/if}</span>
        {#if sheet.secondary_skills.length}<span class="k">Secondary skill:</span><span class="v">{sheet.secondary_skills.join(', ')}</span>{/if}</div>
      {#if profs}
        <div class="f"><span class="k">Weapons:</span><span class="v">{profs.weapons.map((w) => w.name + (w.specialised ? ' (specialised)' : '')).join(', ')}</span></div>
        <div class="f"><span class="k">Non-proficient:</span><span class="v num">{profs.penalty}</span></div>
      {/if}
    </div>
  </div>

  <div class="fcol">
    <figure class="sketch"><figcaption class="cap">Character sketch</figcaption>
      <img alt="Mounted knight, pen and ink by Howard Pyle, 1903 (public domain)" src="/static/img/sketch-placeholder.jpg"></figure>
    <Ribbon text="Notes" />
    <ScrollArea class="notes-sa" style="flex:1" fill={false} label="Notes" scrollerClass="notes">
      <button type="button" class="notes-body" data-modal="modal-notes"><span class="notes-text">{sheet.notes || ' '}</span></button>
    </ScrollArea>
  </div>
</div>
