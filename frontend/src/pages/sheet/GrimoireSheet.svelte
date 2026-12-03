<script>
  // Sheet IV · Grimoire: spells (slot grid, memorised, known), mental powers,
  // and the carried books & scrolls (a cross-reference to Possessions).
  import { title } from '../../lib/format.js';
  import ScrollArea from '../../components/sheaf/ScrollArea.svelte';
  import Ribbon from '../../components/sheaf/Ribbon.svelte';
  import SpellRow from './SpellRow.svelte';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const base = $derived(`/character/${data.character_id}`);
  const spells = $derived(sheet.spell_lists);
  const powers = $derived(sheet.mental_powers);
  // the caster level beside each caster type in the header (multiclass: the
  // casting class's own level; two classes of one type: "level 2/3")
  const levelOf = (id) => sheet.advancement.find((a) => a.class_id === id)?.current_level;
  const casterNote = (ctype) => {
    const lv = sheet.spells.filter((c) => c.caster_type === ctype).map((c) => levelOf(c.class_id)).filter(Boolean);
    return `${ctype} caster${lv.length ? ` · level ${lv.join('/')}` : ''}`;
  };
  // free slots at a circle for one class: the memorise circle POSTs only then
  const freeAt = (classId, level) =>
    sheet.spells.find((c) => c.class_id === classId)?.slot_groups.find((g) => g.level === level)?.free ?? 0;
  // "Memorised today": a block's class slots, filled of available
  const today = (block) => {
    const memo = block.levels.flatMap((l) => l.rows).filter((r) => r.source_kind === 'class' && r.ready + r.spent > 0);
    return {
      used: block.levels.reduce((n, l) => n + l.used, 0),
      cap: block.levels.reduce((n, l) => n + l.cap, 0),
      names: memo.map((r) => r.display_name + (r.ready + r.spent > 1 ? ` ×${r.ready + r.spent}` : '')),
    };
  };
  const ord = (n) => (n === 0 ? 'Cantrips' : `${n}${['th', 'st', 'nd', 'rd'][n] ?? 'th'}`);

  // carried spell sources: loose on the person or in a carried container
  const carried = $derived(sheet.inventory_groups.find((g) => g.kind === 'carried'));
  const books = $derived(carried ? [
    ...carried.spell_sources,
    ...carried.containers.flatMap((c) => c.stowed_spell_sources.map((s) => ({ ...s, inside: c.name }))),
  ] : []);
  const describe = (s) => {
    if (s.kind === 'scroll') return s.caster_type === 'arcane' && !s.unlocked ? 'undeciphered' : `${s.entries.length} spell${s.entries.length === 1 ? '' : 's'}`;
    return `${s.entries.length} spell${s.entries.length === 1 ? '' : 's'}`;
  };
</script>

{#snippet spellList()}
  <Ribbon text="Spells">
    {#snippet tools()}
      <button type="button" class="mini" data-drawer="drawer-spells"><span class="gem"></span>Memorise</button>
      <button type="button" class="mini" data-drawer="drawer-spells"><span class="gem"></span>Manage</button>
    {/snippet}
  </Ribbon>
  {#each spells as block, bi (bi)}
    {@const lv = block.levels.filter((l) => l.cap > 0)}
    {#if lv.length}
      <div class="slots" style="--lv:{lv.length}" aria-label="{title(block.caster_type)} spell slots">
        <div class="hd">{title(block.caster_type)}</div>{#each lv as l (l.level)}<div class="hd">{ord(l.level)}</div>{/each}
        <div class="cap">Slots</div>
        {#each lv as l (l.level)}<div class="num" title="{l.used} of {l.cap} memorised">{#each { length: l.cap } as _, i (i)}<span class={['slot', i < l.used && 'on']}></span>{/each}</div>{/each}
      </div>
    {/if}
  {/each}
  <ScrollArea style="flex:1" label="Spells">
    <ul class="lines spell-lines">
      {#each spells as block, bi (bi)}
        {@const t = today(block)}
        {@const pre = spells.length > 1 ? `${title(block.caster_type)} · ` : ''}
        {@const book = block.caster_type === 'arcane'}
        <li class="grp today"><span class="cap">{pre}Memorised today</span><span class="w">{t.used} of {t.cap}</span></li>
        {#if t.cap === 0}
          <li class="empty">no spell slots yet at this level</li>
        {:else if t.used === 0}
          <li class="empty" data-drawer="drawer-spells">the slate is clean — Memorise ☞</li>
        {:else if book}
          <li class="memo" data-drawer="drawer-spells"><i>{t.names.join(', ')}</i></li>
        {/if}
        {#each block.levels as lvl (lvl.level)}
          <li class="grp"><span class="cap">{pre}{book ? 'In the spell book · ' : ''}{lvl.level === 0 ? 'Cantrips' : `${ord(lvl.level)} circle`}</span>
            <span class="w">{#if lvl.cap}{lvl.used} of {lvl.cap} memorised{/if}</span></li>
          {#each lvl.rows as row (row.modal_id)}<li class="row"><SpellRow {row} {base} showLabels={block.show_labels} free={row.class_id ? freeAt(row.class_id, row.level) : 0} /></li>
          {:else}<li class="empty">{book ? 'none in the book at this circle' : 'none memorised at this circle'}</li>{/each}
        {/each}
      {/each}
    </ul>
  </ScrollArea>
{/snippet}

{#snippet powerList(rows)}
  {#each powers as block (block.class_id)}
    <Ribbon text="Mental Powers">
      {#snippet tools()}<button type="button" class="mini" data-drawer="drawer-powers"><span class="gem"></span>Manage</button>{/snippet}
    </Ribbon>
    <div class="powers-uses">
      <span class="pips">{#each { length: block.uses_remaining } as _, i (i)}<i class="pip on"></i>{/each}{#each { length: block.uses_used } as _, i (i)}<i class="pip"></i>{/each}</span>
      <span class="hint">{block.uses_remaining} of {block.uses_total} uses</span>
      <form method="post" action="{base}/powers/spend"><input type="hidden" name="class_id" value={block.class_id}><button class="mini" disabled={block.uses_remaining === 0}><span class="gem"></span>Use</button></form>
      <form method="post" action="{base}/powers/restore"><input type="hidden" name="class_id" value={block.class_id}><button class="mini" disabled={block.uses_used === 0}>Restore</button></form>
      <form method="post" action="{base}/powers/reset"><input type="hidden" name="class_id" value={block.class_id}><button class="mini">Reset</button></form>
    </div>
    <ScrollArea style={rows ? `flex:none;height:${rows * 31 + 2}px` : 'flex:1'} label="Mental powers">
      <ul class="lines">
        {#each block.known as p (p.power_id)}<li>{p.name}</li>
        {:else}<li class="empty">no powers known yet — Manage ☞</li>{/each}
      </ul>
    </ScrollArea>
    <p class="hint">2/day per level · one power per round · takes effect at the start of the combat sequence.</p>
  {/each}
{/snippet}

{#snippet bookList()}
  <Ribbon text="Books & Scrolls" style="margin-top:6px">
    {#snippet tools()}<button type="button" class="mini" data-drawer="drawer-equip"><span class="gem"></span>Scribe</button>{/snippet}
  </Ribbon>
  <ScrollArea style="flex:1" label="Carried books and scrolls">
    <ul class="lines">
      {#each books as s (s.instance_id)}
        <li data-modal="modal-source-{s.instance_id}">
          <i class="gi" style="--i:url(/static/icons/{s.kind === 'scroll' ? 'scroll-unfurled' : 'evil-book'}.svg)"></i>
          <i>{s.name}</i> <em>{s.inside ? `in ${s.inside} · ` : 'carried · '}{describe(s)}</em><span class="w">☞</span>
        </li>
      {:else}
        <li class="empty">no books or scrolls carried</li>
      {/each}
    </ul>
  </ScrollArea>
{/snippet}

<div class="strip"><h1>Grimoire</h1><span class="of">of <b>{sheet.name}</b></span>
  <span class="r"><span class="hint">{[...spells.map((b) => casterNote(b.caster_type)), ...powers.map((p) => `${p.class_name} powers`)].join(' · ')}</span></span></div>
<div class="cols2">
  <div class="fcol">
    {#if spells.length}{@render spellList()}{:else}{@render powerList(0)}{/if}
  </div>
  <div class="fcol">
    {#if spells.length && powers.length}{@render powerList(6)}{/if}
    {@render bookList()}
  </div>
</div>
