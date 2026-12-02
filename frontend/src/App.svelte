<script>
  import { onMount } from 'svelte';
  import { app, dismissToast, init, refresh } from './lib/state.svelte.js';
  import { closeOverlay, overlay } from './lib/overlay.svelte.js';
  import { installGlobalHandlers } from './lib/events.js';
  import { pages } from './pages/registry.js';
  import NotFound from './pages/NotFound.svelte';

  let { initial = null } = $props();
  // svelte-ignore state_referenced_locally
  init(initial);

  const Page = $derived(pages[app.page] ?? NotFound);

  onMount(() => {
    const uninstall = installGlobalHandlers();
    if (!initial) refresh();
    return uninstall;
  });
</script>

<header class="topbar">
  <a href="/" class="brand">AOSE Character Builder</a>
  <nav>
    {#if app.session.uid}<a href="/campaigns">Campaigns</a>{/if}
    <a href="/settings">Settings</a>
    {#if app.session.email}
      <a href="/logout" class="logout-link">Sign out ({app.session.email})</a>
    {/if}
  </nav>
</header>
<main class="page">
  {#key app.pageKey}
    <Page data={app.data} />
  {/key}
</main>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="scrim" id="scrim" class:on={overlay.id !== null} onclick={() => closeOverlay()}></div>
<div class="app-progress" class:on={app.busy} aria-hidden="true"></div>
<div class="app-toasts" aria-live="assertive">
  {#each app.toasts as t (t.id)}
    <div class="app-toast {t.kind}" role="alert">
      <span>{t.text}</span>
      <button type="button" class="x" aria-label="Dismiss" onclick={() => dismissToast(t.id)}>×</button>
    </div>
  {/each}
</div>
