<script>
  import { signed } from '../../lib/format.js';
  let { data } = $props();
</script>

<h2>Abilities</h2>

{#if !data.abilities_rolled}
  <p class="muted">Roll <strong>3d6 in order</strong>, one score at a time, from
     Strength down to Charisma.</p>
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
{/if}

<table class="abilities-roll">
  <thead><tr><th>Ability</th><th>Dice</th><th>Score</th><th>Mod</th></tr></thead>
  <tbody>
    {#each data.ability_rows as ab (ab.name)}
      <tr class:pending={ab.score == null}>
        <td>{ab.name}</td>
        {#if ab.score != null}
          <td class="muted">{#if ab.dice?.length}{ab.dice.join(' + ')}{/if}</td>
          <td class="num">{ab.score}</td>
          <td class="num">{signed(ab.modifier)}</td>
        {:else if ab.name === data.next_ability}
          <td colspan="3">
            <form method="post" action="/wizard/{data.draft_id}/abilities/roll" class="inline-form">
              <button type="submit" class="primary">Roll {ab.name}</button>
            </form>
          </td>
        {:else}
          <td class="muted" colspan="3">&mdash;</td>
        {/if}
      </tr>
    {/each}
  </tbody>
</table>

{#if data.abilities_rolled}
  {#if data.can_reroll}
    <form method="post" action="/wizard/{data.draft_id}/abilities/reset" class="inline-form">
      <button type="submit">Roll again</button>
    </form>
  {/if}
  <form method="post" action="/wizard/{data.draft_id}/abilities" class="step-form">
    <button type="submit" class="primary">Continue &rarr;</button>
  </form>
{/if}
