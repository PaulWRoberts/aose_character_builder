<script>
  // Spells management drawer: memorised slots, known spells, learn.
  import { SvelteSet } from 'svelte/reactivity';
  import Overlay from '../../components/Overlay.svelte';
  import DetailCard from '../../components/DetailCard.svelte';
  import { title } from '../../lib/format.js';

  let { sheet, base, idp = '' } = $props();

  const expanded = new SvelteSet();
  function toggle(event, uid) {
    if (event.target.closest('form, button, a, select')) return;
    if (expanded.has(uid)) expanded.delete(uid); else expanded.add(uid);
  }
</script>

{#snippet hidden(name, value)}<input type="hidden" {name} {value}>{/snippet}

<Overlay id="{idp}drawer-spells" kind="drawer" tag="aside" label="Manage spells">
  <div class="ov-head"><h3>Spells</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    {#if sheet.spells.length}
      <p class="hint">Arcane: memorise spells from the book below. Memorise the same spell more than once to cast it multiple times. Divine: memorise from the accessible list.</p>
      {#each sheet.spells as block (block.class_id)}
        <div class="ov-section">
          <h4>{block.class_name} — {title(block.caster_type)}</h4>
          {#each block.slot_groups as grp (grp.level)}
            {@const learnable = block.learnable.filter((s) => s.level === grp.level)}
            <div style="margin-bottom:14px">
              <div class="lvl-head"><span>{grp.level === 0 ? 'Cantrips' : `Level ${grp.level}`}</span><span style="font-weight:400;text-transform:none;letter-spacing:0;">slots {grp.slots.length} / {grp.cap}</span></div>
              <table class="dtable">
                <tbody>
                  {#each grp.slots as sv (sv.index)}
                    {@const uid = `slot-${block.class_id}-${sv.index}`}
                    <tr data-detail-toggle={uid} aria-expanded={expanded.has(uid) ? 'true' : 'false'} onclick={(e) => toggle(e, uid)}>
                      <td>{sv.display_name}</td>
                      <td class="n">
                        <span class="pips" style="display:inline-flex">
                          {#if sv.spent}<i class="pip spent"></i>{:else}<i class="pip"></i>{/if}
                        </span>
                      </td>
                      <td class="n">
                        {#if !sv.spent}
                          <form method="post" action="{base}/spells/cast" style="display:inline">
                            {@render hidden('class_id', block.class_id)}{@render hidden('slot_index', sv.index)}
                            <button class="btn link" type="submit">cast</button>
                          </form>
                        {/if}
                        {#if sv.spent}
                          <form method="post" action="{base}/spells/restore" style="display:inline">
                            {@render hidden('class_id', block.class_id)}{@render hidden('slot_index', sv.index)}
                            <button class="btn link" type="submit">restore</button>
                          </form>
                        {/if}
                        <form method="post" action="{base}/spells/clear" style="display:inline">
                          {@render hidden('class_id', block.class_id)}{@render hidden('slot_index', sv.index)}
                          <button class="btn link" type="submit">clear</button>
                        </form>
                      </td>
                    </tr>
                    <tr class={['row-detail', !expanded.has(uid) && 'collapsed']} data-detail-for={uid}>
                      <td colspan="3"><DetailCard card={sv.detail} /></td>
                    </tr>
                  {/each}
                  {#each block.known.filter((s) => s.level === grp.level) as s (s.id)}
                    {@const uid = `known-${block.class_id}-${s.id}`}
                    <tr data-detail-toggle={uid} aria-expanded={expanded.has(uid) ? 'true' : 'false'} onclick={(e) => toggle(e, uid)}>
                      <td style={block.caster_type === 'arcane' ? 'color:var(--gray)' : ''}>{s.name}</td>
                      <td class="n">—</td>
                      <td class="n">
                        <form method="post" action="{base}/spells/assign" style="display:inline">
                          {@render hidden('class_id', block.class_id)}{@render hidden('level', s.level)}
                          {@render hidden('spell_id', s.id)}{@render hidden('reversed', 'false')}
                          <button class="btn link" type="submit">memorise</button>
                        </form>
                        {#if block.caster_type === 'arcane' && s.reversible}
                          <form method="post" action="{base}/spells/assign" style="display:inline">
                            {@render hidden('class_id', block.class_id)}{@render hidden('level', s.level)}
                            {@render hidden('spell_id', s.id)}{@render hidden('reversed', 'true')}
                            <button class="btn link" type="submit">memorise (rev.)</button>
                          </form>
                        {/if}
                        {#if block.can_forget}
                          <form method="post" action="{base}/spells/forget" style="display:inline">
                            {@render hidden('class_id', block.class_id)}{@render hidden('spell_id', s.id)}
                            <button class="btn link" type="submit">forget</button>
                          </form>
                        {/if}
                      </td>
                    </tr>
                    <tr class={['row-detail', !expanded.has(uid) && 'collapsed']} data-detail-for={uid}>
                      <td colspan="3"><DetailCard card={s.detail} /></td>
                    </tr>
                  {/each}
                </tbody>
              </table>
              {#if block.can_learn && learnable.length}
                <form method="post" action="{base}/spells/learn" style="margin-top:6px">
                  {@render hidden('class_id', block.class_id)}
                  <label class="f"><span class="lab">{block.starting_left ? `Starting spell · ${block.starting_left} left to choose` : 'Learn a spell'}</span>
                    <select name="spell_id">
                      {#each learnable as s (s.id)}<option value={s.id}>{s.name}</option>{/each}
                    </select>
                  </label>
                  <button class="btn solid" type="submit">Add to spell book</button>
                </form>
              {/if}
            </div>
          {/each}
        </div>
      {/each}
    {:else}
      <p class="hint">This character is not a spellcaster.</p>
    {/if}
  </div>
</Overlay>
