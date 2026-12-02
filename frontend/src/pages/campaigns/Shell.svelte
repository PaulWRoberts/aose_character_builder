<script>
  // Shared campaign page frame (was campaigns/base.html).
  let { title = 'Campaigns — AOSE', children } = $props();
</script>

<svelte:head><title>{title}</title></svelte:head>

<article class="campaign-shell leafpage ledger">
  <nav class="campaign-nav" aria-label="Campaign navigation"><a href="/campaigns">Campaigns</a><a href="/">My characters</a><a href="/campaigns/receipts">My receipts</a></nav>
  {@render children()}
</article>
