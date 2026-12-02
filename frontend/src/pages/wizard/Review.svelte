<script>
  import { signed } from '../../lib/format.js';
  let { data } = $props();
  const sheet = $derived(data.sheet);
</script>

<h2>Review</h2>
<p>Here's your character. Save to commit, or go back and re-roll anything.</p>

<div class="review-card">
  <header class="review-header">
    <h3>{sheet.name}</h3>
    <p class="subtitle">
      {#if !sheet.race_as_class}{sheet.race_name} &middot; {/if}{sheet.class_summary} &middot; {sheet.alignment}
    </p>
  </header>

  <div class="review-grid">
    <section>
      <h4>Abilities</h4>
      <table>
        <tbody>
          {#each sheet.abilities as ab (ab.ability)}
            <tr>
              <td>{ab.ability}</td>
              <td class="num">{ab.score}</td>
              <td class="num">{signed(ab.modifier)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </section>

    <section>
      <h4>Combat</h4>
      <div class="stat-row"><span>HP</span><span class="stat-big">{sheet.max_hp}</span></div>
      <div class="stat-row"><span>AC</span><span class="stat-big">{sheet.ac_descending}</span></div>
      <div class="stat-row"><span>THAC0</span><span class="stat-big">{sheet.thac0}</span></div>
    </section>

    <section>
      <h4>Saves</h4>
      <table>
        <tbody>
          {#each sheet.saves as s (s.name)}
            <tr><td>{s.label}</td><td class="num">{s.modified}</td></tr>
          {/each}
        </tbody>
      </table>
    </section>

    <section>
      <h4>Movement & XP</h4>
      <div class="stat-row"><span>Move</span><span>{sheet.movement_base}'/turn</span></div>
      <div class="stat-row"><span>XP to L{sheet.next_level}</span><span>{sheet.xp_to_next}</span></div>
      <div class="stat-row"><span>Languages</span><span>{sheet.languages.join(', ')}</span></div>
      {#if sheet.secondary_skills.length}
        <div class="stat-row"><span>Skill</span><span>{sheet.secondary_skills.join(', ')}</span></div>
      {/if}
      {#if sheet.weapon_proficiency_active}
        <div class="stat-row"><span>Profs</span><span>{sheet.proficiencies && sheet.proficiencies.weapons.length ? sheet.proficiencies.weapons.map((w) => w.name).join(', ') : '—'}</span></div>
      {/if}
    </section>
  </div>
</div>

<form method="post" action="/wizard/{data.draft_id}/finalize" class="step-form">
  <button type="submit" class="primary">Save Character &rarr;</button>
</form>
