<script>
  import { app } from '../lib/state.svelte.js';
  let { data } = $props();
</script>

<section class="panel">
  <h1>Page unavailable</h1>
  <p class="muted">{data?.message ?? `The page "${app.page ?? ''}" could not be shown.`}</p>
  <a href="/" class="button">Back to characters</a>
</section>
