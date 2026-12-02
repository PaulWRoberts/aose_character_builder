<script>
  // The live character sheet (was sheet.html). Every action is a form the
  // global submit handler posts with fetch; the fresh payload re-renders here.
  import { onMount, setContext } from 'svelte';
  import { payload } from '../lib/overlay.svelte.js';
  import { capitalize, md, signed, title } from '../lib/format.js';
  import Overlay from '../components/Overlay.svelte';
  import EquipmentUI from '../components/EquipmentUI.svelte';
  import InvPane from './sheet/InvPane.svelte';
  import SpellRow from './sheet/SpellRow.svelte';
  import LevelupChoices from './sheet/LevelupChoices.svelte';
  import Companions from './sheet/Companions.svelte';
  import SpellsDrawer from './sheet/SpellsDrawer.svelte';
  import PowersDrawer from './sheet/PowersDrawer.svelte';
  import SheetModals from './sheet/SheetModals.svelte';
  import InventoryModals from './sheet/InventoryModals.svelte';
  import { range } from '../lib/format.js';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const cid = $derived(data.character_id);
  const base = $derived(`/character/${cid}`);

  setContext('inv', {
    get move_targets() { return data.move_targets; },
    get inv_move_url() { return data.inv_move_url; },
    get ammo_url_prefix() { return data.ammo_url_prefix; },
    get character_id() { return data.character_id; },
  });

  // Share link built client-side so scheme + host match how the viewer arrived.
  let origin = $state('');
  onMount(() => { origin = window.location.origin; });
  let shareInput = $state(null);
  function copyShare() {
    shareInput?.select();
    if (navigator.clipboard) navigator.clipboard.writeText(shareInput.value);
  }

  // XP bar fill (Jinja |round gave a float: "50.0").
  function pct(adv) {
    const span = adv.next_threshold - adv.current_threshold;
    if (span <= 0) return '0';
    const p = Math.round(((adv.current_xp - adv.current_threshold) / span) * 100);
    if (p < 0) return '0';
    if (p > 100) return '100';
    return p.toFixed(1);
  }
  const condMark = 'Has a conditional modifier — tap for details';
  const groupPrefix = (g) => (g.kind === 'carried' || g.kind === 'stashed' ? g.kind : `${g.kind}-${g.id}`);
</script>

<svelte:head><title>{sheet.name} — Character Sheet</title></svelte:head>

{#snippet feature(f, strip)}
  <li class="info" data-modal="modal-feature" data-title={f.name} data-text={md(f.text)}
      data-spell={f.spell_detail ? '1' : undefined}
      {@attach payload({ title: f.name, text: md(f.text), spellDetail: f.spell_detail ?? null })}>
    <span>{f.name}</span>
    <span class="src">{f.source.replaceAll(strip, '')}</span>
  </li>
{/snippet}

<div class="sheet-actions no-print">
  <a href="{base}/print" target="_blank" class="button primary">Print / Save PDF</a>
  <a href="{base}/pdf" class="button">Download PDF</a>
  <a href="/" class="button">Back</a>
  {#if data.campaign_assignment}<a href="/campaigns/{data.campaign_assignment.campaign_id}" class="button">{data.campaign_assignment.name}</a><a href="/campaigns/{data.campaign_assignment.campaign_id}/rules" class="button">GM rules &amp; grandfathered choices</a>{/if}
  {#if data.sharing_available}
    <div class="share-control">
      {#if data.share_token}
        <input type="text" readonly id="share-url" class="share-url" bind:this={shareInput}
               data-path="/share/{data.share_token}" value={origin ? `${origin}/share/${data.share_token}` : ''}
               aria-label="Read-only share link">
        <button type="button" class="button" id="share-copy" onclick={copyShare}>Copy</button>
        <form method="post" action="{base}/share/disable">
          <button class="button" type="submit">Stop sharing</button>
        </form>
      {:else}
        <form method="post" action="{base}/share/enable">
          <button class="button" type="submit">Share read-only link</button>
        </form>
      {/if}
    </div>
  {/if}
  <button class="button" style="margin-left:auto" data-modal="modal-delete">Delete</button>
</div>

<article class="sheet">
  <header class="ident">
    <div class="who">
      <h1>{sheet.name}</h1>
      <div class="tags">
        {#if !sheet.race_as_class}<span class="pill"><b>{sheet.race_name}</b></span>{/if}
        <span class="pill">{sheet.class_summary}</span>
        <span class="pill"><b>{sheet.alignment}</b></span>
      </div>
    </div>
    <div class="xp">
      <div class="xp-controls">
        <form method="post" action="{base}/xp" class="inline-form" data-reset>
          <!-- svelte-ignore a11y_label_has_associated_control -->
          <label class="muted small">Add XP</label>
          <input type="number" name="amount" value="100" step="50" style="width:90px">
          <button class="btn solid" type="submit">Grant</button>
        </form>
        <button class="btn tool" data-modal="modal-drain">Energy Drain</button>
      </div>
      {#each sheet.advancement as adv (adv.class_id)}
        <div class="xp-track">
          <div class="cls">{adv.name} L{adv.current_level}{#if adv.xp_bonus_pct} <span class="muted small" title="Prime-requisite experience adjustment">{signed(adv.xp_bonus_pct)}% XP</span>{/if}</div>
          <div class="bar2">
            {#if adv.at_max}<i style="width:100%"></i>{:else}<i style="width:{pct(adv)}%"></i>{/if}
          </div>
          <div class="num">{adv.current_xp} / {adv.next_threshold || '—'}</div>
          {#if adv.at_max}
            <span class="pill">Max</span>
          {:else if adv.can_level}
            <button class="btn solid" data-modal="modal-levelup-{adv.class_id}">Level Up → {adv.next_level}</button>
          {/if}
        </div>
      {/each}
    </div>
  </header>

  <div class="layout">
    <div class="col">
      <section class="group prominent">
        <div class="bar">Combat <span class="tools"><button class="btn tool" data-modal="modal-rest">Rest</button></span></div>
        <div class="gbody">
          <div class="combat-top">
            <div class="combat-stats">
              <div class="hp-init">
                <div class="field col-field editable" data-pop="pop-hp">
                  <span class="tab">HP</span>
                  <span class="box big">{sheet.current_hp}<span style="font-size:13px;color:var(--gray)"> / {sheet.max_hp}</span></span>
                </div>
                {#if sheet.individual_initiative}
                  <div class="field col-field editable" data-modal="modal-init" title="Show initiative breakdown">
                    <span class="tab">INIT{#if sheet.initiative_has_conditional}<span class="cond-mark" title={condMark}>★</span>{/if}</span>
                    <span class="box" style="font-weight:600">{signed(sheet.initiative_modifier)}</span>
                  </div>
                {/if}
              </div>
              <div class="field col-field editable" data-modal="modal-matrix" title="Show attack breakdown">
                <span class="tab">{sheet.use_ascending ? 'ATTACK' : 'THAC0'}{#if sheet.attack_has_conditional}<span class="cond-mark" title={condMark}>★</span>{/if}</span>
                <span class="box" style="font-weight:600">{sheet.use_ascending ? signed(sheet.attack_bonus) : sheet.thac0}</span>
              </div>
            </div>
            <div class={['shield', sheet.ac_has_conditional && 'clickable']} data-modal={sheet.ac_has_conditional ? 'modal-ac' : undefined}>
              <div class="lab">Armour Class{#if sheet.ac_has_conditional}<span class="cond-mark" title={condMark}>★</span>{/if}</div>
              <div class="ac">{sheet.use_ascending ? sheet.ac_ascending : sheet.ac_descending}</div>
              <div class="unarm">unarmoured <b>{sheet.use_ascending ? sheet.unarmored_ac_ascending : sheet.unarmored_ac_descending}</b></div>
            </div>
          </div>
          {#if sheet.is_dead}<div class="is-dead">&#9760; Dead</div>{/if}
          <div class="move3">
            <div class="m"><div class="d">Explore</div><div class="v">{sheet.movement_base}′<small>/turn</small></div></div>
            <div class="m"><div class="d">Encounter</div><div class="v">{sheet.movement_encounter}′<small>/rnd</small></div></div>
            <div class="m"><div class="d">Overland</div><div class="v">{sheet.movement_overland}<small>mi/day</small></div></div>
          </div>
          {#if sheet.movement_base === 0}
            <p style="margin:6px 0 0;font-size:11px;color:var(--stamp);font-family:var(--display);text-transform:uppercase;letter-spacing:.05em;">Over-encumbered — drop or stash items to move.</p>
          {/if}
        </div>
      </section>

      <section class="group">
        <div class="bar">Abilities &amp; Saves</div>
        <div class="gbody">
          <div class="abilities">
            {#each sheet.abilities as ab (ab.ability)}
              <div class="abil-cell">
                <span class="ab clickable" data-modal="modal-ability-{ab.ability}">{ab.ability.slice(0, 3)}{#if ab.has_conditional}<span class="cond-mark" title={condMark}>★</span>{/if}</span>
                <span class="sc clickable" data-modal="modal-ability-{ab.ability}">{ab.score}{#if ab.score !== ab.base_score}<sup class="muted">({ab.base_score})</sup>{/if}</span>
                <span class="rt">
                  <span class="tmp editable" data-pop="pop-temp" data-ability={ab.ability}
                        {@attach payload({ ability: ab.ability, tempDelta: ab.temp_delta })}>tmp {ab.temp_delta === 0 ? '±0' : signed(ab.temp_delta)}</span>
                </span>
              </div>
            {/each}
          </div>
          <div class="subhead">Saving Throws</div>
          <div class="saves">
            {#each sheet.saves as s (s.name)}
              <div class="save clickable" data-modal="modal-save-{s.name}">
                <span class="cap">{s.label[0]}</span>
                <span class="nm">{s.label}{#if s.lines.some((l) => l.conditional)} <span class="cond-mark">★</span>{/if}</span>
                <span class="tg">{s.modified}{#if s.modified !== s.base}<sup class="muted">({s.base})</sup>{/if}</span>
              </div>
            {/each}
          </div>
          {#if sheet.situational_saves.length}
            <div class="save-notes">
              {#each sheet.situational_saves as sn, i (i)}
                <div class="save-note">+{sn.bonus} vs {sn.vs}
                  <span class="muted">({sn.source})</span></div>
              {/each}
            </div>
          {/if}
        </div>
      </section>
    </div>

    <div class="col">
      <section class="group">
        <div class="bar">Class &amp; Race Features</div>
        <div class="gbody scroll" style="max-height:300px">
          <ul class="feat-list">
            {#each sheet.race_features as f, i (i)}{@render feature(f, 'Race: ')}{/each}
            {#each sheet.class_features as f, i (i)}{@render feature(f, 'Class: ')}{/each}
          </ul>
        </div>
      </section>

      <section class="group">
        <div class="bar">Languages, Notes &amp; Skills</div>
        <div class="gbody scroll" style="max-height:230px">
          <div class="subhead">Languages</div>
          <p style="margin:0 0 4px">{sheet.languages.length ? sheet.languages.join(', ') : '—'}</p>
          <p style="margin:0 0 4px;font-size:11px;">Literacy: <strong>{capitalize(sheet.literacy)}</strong></p>
          {#if sheet.broken_speech}<p style="margin:0 0 4px;font-size:11px;color:var(--stamp);">Speaks only in broken sentences (INT 3).</p>{/if}
          {#if sheet.secondary_skills.length}
            <div class="subhead">Secondary Skill</div>
            <p style="margin:0 0 4px">{sheet.secondary_skills.join(', ')}</p>
          {/if}
          {#if sheet.weapon_proficiency_active && sheet.proficiencies && sheet.proficiencies.weapons.length}
            <div class="subhead">Weapon Proficiencies</div>
            <p style="margin:0 0 4px">{sheet.proficiencies.weapons.map((w) => w.name + (w.specialised ? ' (specialised)' : '')).join(', ')}</p>
            <p style="margin:0 0 4px;font-size:11px;">Non-proficiency penalty: <strong>−{-sheet.proficiencies.penalty}</strong></p>
          {/if}
          <LevelupChoices {sheet} characterId={cid} />
          <div class="subhead">Notes</div>
          <div class="notes-body" data-modal="modal-notes">{sheet.notes}</div>
          {#if sheet.notes}<p class="print-only" style="white-space:pre-wrap;margin:0 0 4px;">{sheet.notes}</p>{/if}
        </div>
      </section>
    </div>

    <div class="col col-inventory">
      <section class="group">
        <div class="bar">Inventory
          <span class="tools">
            {#if sheet.carried_weight_cn !== null}
              <span class="meta">{sheet.carried_weight_cn} / {sheet.max_load} cn{#if sheet.current_weight_band} · {sheet.current_weight_band}{/if}</span>
            {/if}
            <span class="meta">{sheet.total_wealth_gp} gp wealth</span>
            {#if sheet.encumbrance_table}<button class="btn tool" data-modal="modal-encumbrance">Thresholds</button>{/if}
            <button class="btn tool" data-drawer="drawer-equip">Manage</button>
          </span>
        </div>
        <div class="gbody scroll" style="max-height:560px">
          <div class="inv-accordion no-print">
            {#each sheet.inventory_groups as group (`${group.kind}:${group.id ?? ''}`)}
              <InvPane {group} prefix={groupPrefix(group)} open={group.kind === 'carried'} />
            {/each}

            <details class="inv-pane" data-pane-kind="other">
              <summary class="inv-pane-head">
                <span class="inv-pane-name">Other Possessions</span>
                <span class="tag faint">notes</span>
                <span class="inv-pane-summary">{sheet.other_possessions.length} item{sheet.other_possessions.length === 1 ? '' : 's'}</span>
              </summary>
              <div class="inv-pane-body">
                {#if sheet.other_possessions.length}
                  <ul class="inv-list">
                    {#each sheet.other_possessions as item, i (i)}
                      <li><span>{item}</span>
                        <form method="post" action="{base}/possessions/remove" style="margin:0">
                          <input type="hidden" name="index" value={i}>
                          <button type="submit" class="btn link" style="padding:0 2px;margin:0" title="Remove">×</button>
                        </form>
                      </li>
                    {/each}
                  </ul>
                {:else}
                  <p class="hint" style="margin:4px 0">No custom items yet.</p>
                {/if}
                <form method="post" action="{base}/possessions/add" class="inline-form" style="padding:6px 0 0;width:100%" data-reset>
                  <input type="text" name="text" placeholder="Custom item (e.g. bronze key)…" style="flex:1;min-width:0;font-size:13px">
                  <button type="submit" class="btn">Add</button>
                </form>
              </div>
            </details>
          </div>

          <div class="print-only">
            {#each sheet.inventory_groups as group (`${group.kind}:${group.id ?? ''}`)}
              {#if group.loose.length || group.equipped.length || group.containers.length || group.coins.length}
                <h3>{group.label}</h3>
                <ul>
                  {#each group.equipped as row, i (i)}<li>{row.name}{#if row.count > 1} ×{row.count}{/if} <em>(equipped)</em></li>{/each}
                  {#each group.loose as row, i (i)}<li>{row.name}{#if row.count > 1} ×{row.count}{/if}</li>{/each}
                  {#each group.containers as c (c.instance_id)}<li><strong>{c.name}</strong>: {#if c.contents.length}{c.contents.map((r) => r.name + (r.count > 1 ? ` ×${r.count}` : '')).join(', ')}{:else}empty{/if}</li>{/each}
                  {#each group.coins as c (c.denom)}<li>{c.count} {c.denom}</li>{/each}
                </ul>
              {/if}
            {/each}
            {#if sheet.other_possessions.length}
              <h3>Other Possessions</h3>
              <ul>{#each sheet.other_possessions as item, i (i)}<li>{item}</li>{/each}</ul>
            {/if}
          </div>
        </div>
      </section>
    </div>
  </div>

  {#if sheet.spell_lists.length || sheet.mental_powers.length || sheet.innate_abilities.length}
    <div class="spells-fullwidth">
      {#each sheet.spell_lists as block, bi (bi)}
        <section class="group">
          <div class="bar">Spells — {title(block.caster_type)}
            <span class="tools">
              {#each block.levels as lvl (lvl.level)}<span class="meta">{lvl.level === 0 ? 'Cantrips' : `L${lvl.level}`} {lvl.used}/{lvl.cap}</span>{/each}
              <button class="btn tool" data-drawer="drawer-spells">Manage</button>
            </span>
          </div>
          <div class="gbody scroll" style="max-height:360px">
            {#each block.levels as lvl (lvl.level)}
              <div class="lvl-head"><span>{lvl.level === 0 ? 'Cantrips' : `Level ${lvl.level}`}</span></div>
              {#each lvl.rows as row (row.modal_id)}<SpellRow {row} showLabels={block.show_labels} />
              {:else}<p class="hint" style="margin:4px 0">None at this level.</p>{/each}
            {/each}
            <div class="cast-legend">
              <span><i class="pip"></i> cast ready</span>
              <span><i class="pip spent"></i> spent</span>
              <span><span class="known-tag">known</span> not memorised</span>
            </div>
          </div>
        </section>
      {/each}

      {#each sheet.mental_powers as block (block.class_id)}
        <section class="group">
          <div class="bar">Mental Powers
            <span class="tools">
              <span class="meta">{block.uses_remaining}/{block.uses_total} uses</span>
              <button class="btn tool" data-drawer="drawer-powers">Manage</button>
            </span>
          </div>
          <div class="gbody scroll" style="max-height:360px">
            <div class="pips" style="margin:2px 0 6px">
              {#each range(block.uses_remaining) as i (i)}<i class="pip"></i>{/each}
              {#each range(block.uses_used) as i (i)}<i class="pip spent"></i>{/each}
            </div>
            <div style="display:flex;gap:4px;margin-bottom:8px">
              <form method="post" action="{base}/powers/spend">
                <input type="hidden" name="class_id" value={block.class_id}>
                <button class="btn" disabled={block.uses_remaining === 0}>Use −</button>
              </form>
              <form method="post" action="{base}/powers/restore">
                <input type="hidden" name="class_id" value={block.class_id}>
                <button class="btn" disabled={block.uses_used === 0}>Restore +</button>
              </form>
              <form method="post" action="{base}/powers/reset">
                <input type="hidden" name="class_id" value={block.class_id}>
                <button class="btn">Reset</button>
              </form>
            </div>
            {#each block.known as p (p.power_id)}
              <div class="spell"><span class="snm">{p.name}</span></div>
            {:else}
              <p class="hint" style="margin:4px 0">No powers known yet — use Manage.</p>
            {/each}
            <p class="hint" style="margin-top:6px">2/day per level · One power per round · Takes effect at start of combat sequence.</p>
          </div>
        </section>
      {/each}

      {#if sheet.innate_abilities.length}
        <section class="group">
          <div class="bar">Innate Abilities
            <span class="tools"><span class="meta">resets on rest</span></span>
          </div>
          <div class="gbody scroll" style="max-height:240px">
            {#each sheet.innate_abilities as ab (ab.id)}
              <div class={['spell', ab.remaining === 0 && 'allspent']} data-modal="modal-innate-{ab.id}">
                <span class="snm">{ab.name}</span>
                <span class="pips">
                  {#each range(ab.remaining) as i (i)}<i class="pip"></i>{/each}
                  {#each range(ab.used) as i (i)}<i class="pip spent"></i>{/each}
                </span>
              </div>
            {/each}
            <div class="cast-legend">
              <span><i class="pip"></i> ready</span>
              <span><i class="pip spent"></i> spent</span>
            </div>
          </div>
        </section>
      {/if}
    </div>
  {/if}

  {#if sheet.companions}<Companions {sheet} characterId={cid} />{/if}

  <footer class="sheet-foot">
    <span>Encumbrance: <b>{title(sheet.encumbrance_mode)}</b></span>
    {#if sheet.enabled_optional_rules.length}
      <span>Optional rules: <b>{sheet.enabled_optional_rules.join(' · ')}</b></span>
    {/if}
  </footer>
</article>

<Overlay id="drawer-equip" kind="drawer" tag="aside" label="Manage equipment">
  <div class="ov-head">
    <h3>Manage Inventory</h3>
    <span class="tag" style="margin-left:6px;background:var(--box);color:var(--ink)">{sheet.coins.gp} gp</span>
    <button class="x" data-close>×</button>
  </div>
  <div class="ov-body">
    <EquipmentUI {data} />
  </div>
</Overlay>

<SpellsDrawer {sheet} characterId={cid} />
{#if sheet.mental_powers.length}<PowersDrawer {sheet} characterId={cid} />{/if}
<SheetModals {data} />
<InventoryModals {data} />
