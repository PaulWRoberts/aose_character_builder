<script>
  import { signed } from '../../lib/format.js';
  let { data } = $props();
</script>

<h2>Abilities</h2>

{#if !data.abilities_rolled}
  <p class="muted">Roll <strong>3d6 in order</strong> for your six ability scores.
     Once rolled they're fixed for this character.</p>
  <form method="post" action="/wizard/{data.draft_id}/abilities/roll" class="inline-form">
    <button type="submit" class="primary">Roll 3d6</button>
  </form>
{:else}
  <p class="muted">Rolled 3d6 in order.</p>
  {#if data.subpar}
    <p class="creation-warning">
      <strong>Sub-par character:</strong> all six scores are 8 or lower. The rules
      let you start over &mdash; use <em>Roll again</em> below for a fresh set, or
      proceed as-is.
    </p>
  {/if}
  {#if data.rock_bottom?.length}
    <p class="creation-note">
      {data.rock_bottom.map((name) => `${name} is 3 — extremely low.`).join(' ')}
      You may use <em>Roll again</em> for a fresh set.
    </p>
  {/if}
  <table class="abilities-roll">
    <thead><tr><th>Ability</th><th>Dice</th><th>Score</th><th>Mod</th></tr></thead>
    <tbody>
      {#each data.ability_rows as ab (ab.name)}
        <tr>
          <td>{ab.name}</td>
          <td class="muted">{#if ab.dice?.length}{ab.dice.join(' + ')}{/if}</td>
          <td class="num">{ab.score}</td>
          <td class="num">{signed(ab.modifier)}</td>
        </tr>
      {/each}
    </tbody>
  </table>
  {#if data.can_reroll}
    <form method="post" action="/wizard/{data.draft_id}/abilities/roll" class="inline-form">
      <button type="submit">Roll again</button>
    </form>
  {/if}
  <form method="post" action="/wizard/{data.draft_id}/abilities" class="step-form">
    <button type="submit" class="primary">Continue &rarr;</button>
  </form>
{/if}
