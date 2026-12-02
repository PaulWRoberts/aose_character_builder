<script>
  // One spell line (was spell_row): pips, known tag, block reason.
  import { range } from '../../lib/format.js';
  let { row, showLabels = false } = $props();
</script>

<div class={['spell', row.ready === 0 && row.spent > 0 && 'allspent', !row.castable && 'locked']}
     data-modal={row.modal_id}>
  <span class="snm">{row.display_name}{#if showLabels} <em class="src-tag">{row.source_label}</em>{/if}</span>
  {#if row.ready > 0 || row.spent > 0}
    <span class="pips" title={row.block_reason || undefined}>
      {#each range(row.ready) as i (i)}<i class={['pip', !row.castable && 'locked-pip']}></i>{/each}
      {#each range(row.spent) as i (i)}<i class="pip spent"></i>{/each}
    </span>
  {:else if row.known}
    <span class="known-tag">known</span>
  {/if}
  {#if !row.castable && row.block_reason}
    <span class="hint scroll-reason">{row.block_reason}</span>
  {/if}
</div>
