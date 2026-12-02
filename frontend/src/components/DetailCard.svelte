<script>
  // Structured detail renderer for row expanders and modals:
  // card = { stats: [{label, value}], description }.
  import { md } from '../lib/format.js';
  let { card } = $props();
</script>

{#if card}
  <div class="detail-card">
    {#if card.stats?.length}
      <dl class="detail-stats">
        {#each card.stats as s, i (i)}
          <div><dt>{s.label}</dt><dd>{s.value}</dd></div>
        {/each}
      </dl>
    {/if}
    {#if card.description}<div class="detail-desc prose">{@html md(card.description)}</div>{/if}
  </div>
{/if}
