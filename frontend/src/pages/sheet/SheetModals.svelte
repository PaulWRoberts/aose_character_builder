<script>
  // The sheet's stat / action overlays (everything but inventory and drawers).
  import Overlay from '../../components/Overlay.svelte';
  import DetailCard from '../../components/DetailCard.svelte';
  import SpellModal from './SpellModal.svelte';
  import { overlay } from '../../lib/overlay.svelte.js';
  import { md, signed } from '../../lib/format.js';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const cid = $derived(data.character_id);
  const base = $derived(`/character/${cid}`);
  const spellRows = $derived(sheet.spell_lists.flatMap((b) => b.levels.flatMap((l) => l.rows)));
  const table = $derived(sheet.encumbrance_table);
  const bonus = (n) => (n >= 0 ? `+${n}` : `${n}`);

  // Energy drain: confirm, as the old inline onsubmit did.
  function confirmDrain(event) {
    const levels = event.currentTarget.elements.levels.value;
    if (!confirm(`Energy drain ${levels} level(s)? This is permanent.`)) event.preventDefault();
  }

  // Delete: the typed name must match; cleared whenever the modal closes.
  let deleteName = $state('');
  let deleteError = $state(false);
  $effect(() => {
    if (overlay.id !== 'modal-delete') { deleteName = ''; deleteError = false; }
  });
  function confirmDelete(event) {
    if (deleteName.trim().toLowerCase() !== sheet.name.toLowerCase()) {
      event.preventDefault();
      deleteName = '';
      deleteError = true;
    }
  }
</script>

{#snippet loadout()}
  <label class="f"><span class="lab">Spell loadout</span>
    <select name="mode">
      <option value="restore">Restore previous</option>
      <option value="clear">Clear all</option>
      <option value="keep">Keep as-is</option>
    </select>
  </label>
{/snippet}

<!-- feature / item detail: filled from the trigger -->
<Overlay id="modal-feature" label="Detail">
  <div class="ov-head"><h3 data-role="title">{overlay.payload.title || 'Detail'}</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <p data-role="text" style="font-size:15px;margin:0">{@html overlay.payload.text ?? ''}</p>
    {#if overlay.payload.spellDetail}
      {#key overlay.payload}
        <details data-role="spell" style="margin-top:10px">
          <summary>Spell details</summary>
          <div data-role="spell-body" style="margin-top:6px"><DetailCard card={overlay.payload.spellDetail} /></div>
        </details>
      {/key}
    {/if}
  </div>
</Overlay>

<Overlay id="modal-ac" label="Armour Class">
  <div class="ov-head"><h3>Armour Class</h3><button class="x" data-close>×</button></div>
  <div class="ov-body" style="font-size:14px">
    <p style="margin:0 0 6px">
      Armour Class <strong>{sheet.use_ascending ? sheet.ac_ascending : sheet.ac_descending}</strong>
      <span class="muted">({sheet.use_ascending ? `descending ${sheet.ac_descending}` : `ascending ${sheet.ac_ascending}`})</span>
    </p>
    <ul style="list-style:none;margin:0;padding:0">
      {#each sheet.ac_lines as ln, i (i)}
        <li style="margin:2px 0">
          <strong>{ln.source}:</strong> {ln.effect}
          {#if ln.conditional}<span class="muted"> — {ln.note}</span>{/if}
        </li>
      {/each}
    </ul>
  </div>
</Overlay>

{#if sheet.individual_initiative}
  <Overlay id="modal-init" label="Initiative">
    <div class="ov-head"><h3>Initiative</h3><button class="x" data-close>×</button></div>
    <div class="ov-body" style="font-size:14px">
      <p style="margin:0 0 6px">Initiative modifier <strong>{signed(sheet.initiative_modifier)}</strong></p>
      <ul style="list-style:none;margin:0;padding:0">
        {#each sheet.initiative_lines as ln, i (i)}
          <li style="margin:2px 0">
            <strong>{ln.source}:</strong>
            {bonus(ln.bonus)}
            {#if ln.conditional}<span class="muted"> — {ln.note}</span>{/if}
          </li>
        {/each}
      </ul>
    </div>
  </Overlay>
{/if}

{#each sheet.saves as s (s.name)}
  <Overlay id="modal-save-{s.name}" label="{s.label} save">
    <div class="ov-head"><h3>{s.label}</h3><button class="x" data-close>×</button></div>
    <div class="ov-body" style="font-size:14px">
      <p style="margin:0 0 6px">Base <strong>{s.base}</strong> → Modified <strong>{s.modified}</strong></p>
      {#if s.lines.length}
        <ul style="list-style:none;margin:0;padding:0">
          {#each s.lines as ln, i (i)}
            <li style="margin:2px 0">
              <strong>{ln.source}:</strong>
              {ln.bonus >= 0 ? `+${ln.bonus} bonus` : `${ln.bonus} penalty`}
              {#if ln.conditional}<span class="muted"> — {ln.note}</span>{/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted" style="margin:0">No modifiers — base value applies.</p>
      {/if}
    </div>
  </Overlay>
{/each}

{#each sheet.abilities as ab (ab.ability)}
  <Overlay id="modal-ability-{ab.ability}" label={ab.ability}>
    <div class="ov-head"><h3>{ab.ability}</h3><button class="x" data-close>×</button></div>
    <div class="ov-body" style="font-size:14px">
      <p style="margin:0 0 6px">Base <strong>{ab.base_score}</strong> → Computed <strong>{ab.score}</strong></p>
      {#if ab.lines.length}
        <ul style="list-style:none;margin:0 0 10px;padding:0">
          {#each ab.lines as ln, i (i)}
            <li style="margin:2px 0">
              <strong>{ln.source}:</strong> {ln.effect}
              {#if ln.conditional}<span class="muted"> — conditional{#if ln.note} ({ln.note}){/if}</span>{/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted" style="margin:0 0 10px">No modifiers — base value applies.</p>
      {/if}
      {#if ab.table?.length}
        <div class="subhead" style="margin:0 0 4px">At {ab.ability} {ab.score}</div>
        <table class="kv" style="width:100%">
          <tbody>
            {#each ab.table as c, i (i)}
              <tr><td>{c.label}{#if c.note} <span class="muted">{c.note}</span>{/if}</td><td class="num">{c.value}</td></tr>
            {/each}
          </tbody>
        </table>
      {/if}
    </div>
  </Overlay>
{/each}

{#each spellRows as row (row.modal_id)}<SpellModal {row} characterId={cid} />{/each}

{#each sheet.innate_abilities as ab (ab.id)}
  <Overlay id="modal-innate-{ab.id}" label={ab.name}>
    <div class="ov-head"><h3>{ab.name}</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <div class="prose">{@html md(ab.text)}</div>
      {#if ab.spell_detail}
        <details style="margin-top:10px">
          <summary>Spell details</summary>
          <div style="margin-top:6px"><DetailCard card={ab.spell_detail} /></div>
        </details>
      {/if}
      <p class="hint" style="margin:10px 0 0">{ab.remaining} / {ab.max_uses} uses remaining today · resets on rest.</p>
      <div class="row-actions">
        <form method="post" action="{base}/innate/spend" style="display:inline">
          <input type="hidden" name="ability_id" value={ab.id}>
          <button class="btn solid" type="submit" data-close disabled={ab.remaining === 0}>Use</button>
        </form>
        <form method="post" action="{base}/innate/restore" style="display:inline">
          <input type="hidden" name="ability_id" value={ab.id}>
          <button class="btn" type="submit" data-close disabled={ab.used === 0}>Restore</button>
        </form>
      </div>
    </div>
  </Overlay>
{/each}

<Overlay id="modal-drain" label="Energy Drain">
  <div class="ov-head"><h3>Energy Drain</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <p class="muted small">
      Permanently drains experience levels LIFO from the most recently advanced
      class.  Removes the matching Hit Dice and now-inaccessible spells.
      This is a GM action and cannot be undone.
    </p>
    <form method="post" action="{base}/energy-drain" onsubmit={confirmDrain} data-reset>
      <div class="inline-form">
        <input type="number" name="levels" value="1" min="1">
        <label><input type="radio" name="xp_mode" value="midpoint"> Midpoint</label>
        <label><input type="radio" name="xp_mode" value="new_min" checked> New min</label>
        <button class="btn danger" type="submit">Drain</button>
      </div>
    </form>
  </div>
</Overlay>

{#each sheet.level_up_modals as m (m.class_id)}
  {@const lu = `${base}/level-up/${m.class_id}`}
  <Overlay id="modal-levelup-{m.class_id}" label="Level Up: {m.class_name}">
    <div class="ov-head">
      <h3>{m.class_name} — Level {m.next_level}</h3>
      <button class="x" data-close>×</button>
    </div>
    <div class="ov-body">
      {#if m.at_name_level}
        <p class="muted small">
          Past name level — gains a flat <strong>+{m.flat_hp}</strong> HP. No Hit Die is rolled.
        </p>
        <form method="post" action="{lu}/confirm" class="inline-form">
          <button class="btn solid" type="submit">Confirm Level Up</button>
        </form>
        <form method="post" action="{lu}/cancel" class="inline-form" style="margin-top:6px">
          <button class="btn" type="submit">Cancel</button>
        </form>
      {:else}
        <p class="muted small">
          Rolls <strong>{m.hit_die}</strong> for the new level. CON modifier:
          <strong>{signed(m.con_mod)}</strong> (applied as part of total HP).
        </p>
        {#if m.pending === null || m.pending === undefined}
          <form method="post" action="{lu}/roll" class="inline-form">
            <button class="btn solid" type="submit">Roll HP</button>
          </form>
        {:else}
          <p>Rolled: <span class="stat-big">{m.pending}</span></p>
          <div class="inline-form" style="gap:6px">
            {#if !m.strict_mode}
              <form method="post" action="{lu}/roll" class="inline-form">
                <button class="btn" type="submit">Re-roll</button>
              </form>
            {/if}
            <form method="post" action="{lu}/confirm" class="inline-form">
              <button class="btn solid" type="submit">Confirm Level Up</button>
            </form>
          </div>
        {/if}
        <form method="post" action="{lu}/cancel" class="inline-form" style="margin-top:6px">
          <button class="btn" type="submit">Cancel</button>
        </form>
      {/if}
      {#if sheet.level_choices.length}
        <p class="muted small" style="margin-top:8px">
          You have selections to make below (new proficiencies/talents) — they appear on your sheet after confirming.
        </p>
      {/if}
    </div>
  </Overlay>
{/each}

<Overlay id="modal-matrix" label="Attack">
  <div class="ov-head"><h3>Attack — {#if sheet.use_ascending}Attack Bonus {signed(sheet.attack_bonus)}{:else}THAC0 {sheet.thac0}{/if}</h3><button class="x" data-close>×</button></div>
  <div class="ov-body matrix" style="font-size:14px">
    <p style="margin:0 0 6px">
      {#if sheet.use_ascending}Attack Bonus <strong>{signed(sheet.attack_bonus)}</strong>{:else}THAC0 <strong>{sheet.thac0}</strong>{/if}
    </p>
    {#if sheet.attack_lines.length}
      <ul style="list-style:none;margin:0 0 10px;padding:0">
        {#each sheet.attack_lines as ln, i (i)}
          <li style="margin:2px 0">
            <strong>{ln.source}:</strong>
            {ln.bonus >= 0 ? `+${ln.bonus} bonus` : `${ln.bonus} penalty`}
            {#if ln.conditional}<span class="muted"> — {ln.note}</span>{/if}
          </li>
        {/each}
      </ul>
    {/if}
    {#if !sheet.use_ascending}
      <p class="hint">Roll needed to hit each descending Armour Class (before per-weapon bonuses).</p>
      <div class="cells">
        {#each [9, 8, 7, 6, 5, 4, 3, 2, 1, 0] as ac (ac)}
          <div>
            <div class="ac">{ac === 9 ? 'AC 9' : ac}</div>
            <div class="hit">{sheet.thac0 - ac}</div>
          </div>
        {/each}
      </div>
    {/if}
  </div>
</Overlay>

{#if table}
  <Overlay id="modal-encumbrance" label="Encumbrance">
    <div class="ov-head"><h3>Encumbrance</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      {#if sheet.carried_weight_cn !== null}
        <div class="kv"><span class="k">Carried</span><span class="v">{sheet.carried_weight_cn} / {sheet.max_load} cn</span></div>
      {/if}
      {#if sheet.current_weight_band}
        <div class="kv"><span class="k">Current band</span><span class="v stamp">{sheet.current_weight_band}</span></div>
      {/if}
      {#if table.mode === 'basic'}
        <form method="post" action="{base}/carrying-treasure" class="inline-form" style="margin:8px 0;">
          <input type="hidden" name="value" value={sheet.carrying_treasure ? 'false' : 'true'}>
          <button class="btn" type="submit">{sheet.carrying_treasure ? 'Carrying treasure ✓' : 'Not carrying treasure'}</button>
        </form>
      {/if}
      <table class="dtable" style="margin-top:12px">
        <thead>
          <tr>
            <th></th>
            {#each table.columns as col, i (i)}<th class="n">{col}</th>{/each}
          </tr>
        </thead>
        <tbody>
          {#each table.rows as row, i (i)}
            <tr style={row.is_current_row ? 'background:var(--ink);color:#f7f5ed' : ''}>
              <td>{row.label}</td>
              {#each row.movements as mv, j (j)}<td class="n">{mv}′</td>{/each}
            </tr>
          {/each}
        </tbody>
      </table>
      {#if sheet.treasure_weight_cn}
        <div class="kv" style="margin-top:8px"><span class="k">Treasure weight</span><span class="v">{sheet.treasure_weight_cn} cn</span></div>
      {/if}
    </div>
  </Overlay>
{/if}

<Overlay id="modal-notes" label="Edit notes">
  <div class="ov-head"><h3>Notes</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <form method="post" action="{base}/notes/set">
      <textarea name="notes" rows="8" value={sheet.notes}></textarea>
      <div class="row-actions" style="margin-top:12px">
        <button class="btn solid" type="submit" data-close>Save notes</button>
      </div>
    </form>
  </div>
</Overlay>

<Overlay id="modal-rest" label="Rest">
  <div class="ov-head"><h3>Rest</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    {#if sheet.is_dead}
      <p class="hint">A dead character cannot rest.</p>
    {:else}
      {#if sheet.spells.length}
        <div class="ov-section">
          <h4>Night Rest — Memorise Spells</h4>
          <form method="post" action="{base}/rest/night">
            {@render loadout()}
            <button class="btn solid" type="submit" data-close>Rest &amp; Memorise</button>
          </form>
        </div>
      {/if}
      <div class="ov-section">
        <h4>Full Day Rest</h4>
        {#if sheet.pending_rest_heal === null || sheet.pending_rest_heal === undefined}
          <form method="post" action="{base}/rest/full-day/roll">
            <button class="btn solid" type="submit">Roll 1d3</button>
          </form>
        {:else}
          <p style="margin:0 0 8px">Rolled: <span class="stat-big">{sheet.pending_rest_heal}</span></p>
          {#if !sheet.strict_mode}
            <form method="post" action="{base}/rest/full-day/roll" style="margin-bottom:6px">
              <button class="btn" type="submit">Re-roll</button>
            </form>
          {/if}
          <form method="post" action="{base}/rest/full-day">
            {#if sheet.spells.length}
              {@render loadout()}
            {:else}
              <input type="hidden" name="mode" value="keep">
            {/if}
            <button class="btn solid" type="submit" data-close>Full Day Rest</button>
          </form>
        {/if}
      </div>
    {/if}
  </div>
</Overlay>

<Overlay id="pop-hp" kind="pop" label="Hit points">
  <h4>Hit Points — {sheet.current_hp} / {sheet.max_hp}</h4>
  <form method="post" action="{base}/hp/damage" data-reset>
    <div class="inline-form"><input type="number" name="amount" value="1" min="0"><button class="btn" type="submit">Damage</button></div>
  </form>
  <form method="post" action="{base}/hp/heal" data-reset>
    <div class="inline-form"><input type="number" name="amount" value="1" min="0"><button class="btn" type="submit">Heal</button></div>
  </form>
  <form method="post" action="{base}/hp/set">
    <div class="inline-form"><input type="number" name="value" value={sheet.current_hp} min="0" max={sheet.max_hp}><button class="btn solid" type="submit">Set</button></div>
  </form>
</Overlay>

<Overlay id="pop-temp" kind="pop" label="Temporary modifier">
  <h4><span data-role="ability">{overlay.payload.ability || 'Ability'}</span> — temporary</h4>
  <form method="post" action="{base}/abilities/temp-modifier" id="temp-mod-form">
    <input type="hidden" name="ability" id="temp-mod-ability" value={overlay.payload.ability ?? ''}>
    <div class="inline-form"><input type="number" name="value" id="temp-mod-value" value={overlay.payload.tempDelta ?? 0} step="1"><button class="btn solid" data-close type="submit">Set</button></div>
  </form>
  <p class="hint" style="margin:4px 0 0">Signed, e.g. −2 for drain.</p>
</Overlay>

<Overlay id="modal-delete" label="Delete Character" data-character-name={sheet.name.toLowerCase()}>
  <div class="ov-head"><h3>Delete Character</h3><button class="x" data-close>×</button></div>
  <div class="ov-body">
    <p class="muted small">This is permanent and cannot be undone. Type the character's name to confirm.</p>
    <p id="delete-name-error" class="muted small" style="color:var(--stamp);margin-top:6px" style:display={deleteError ? null : 'none'}>That name didn't match — try again.</p>
    <form id="delete-form" method="post" action="{base}/delete" style="margin-top:10px" onsubmit={confirmDelete}>
      <div class="inline-form">
        <input type="text" id="delete-confirm-input" name="confirm_name" bind:value={deleteName}
               placeholder={sheet.name} autocomplete="off" style="flex:1">
        <button class="btn danger" type="submit">Delete</button>
      </div>
    </form>
  </div>
</Overlay>
