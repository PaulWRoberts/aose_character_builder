<script>
  import { onMount } from 'svelte';
  import { app, dismissToast, init, refresh } from './lib/state.svelte.js';
  import { closeOverlay, overlay } from './lib/overlay.svelte.js';
  import { installGlobalHandlers } from './lib/events.js';
  import { pages } from './pages/registry.js';
  import NotFound from './pages/NotFound.svelte';
  import DiceToggle from './components/DiceToggle.svelte';
  import { warmUp } from './lib/dice.svelte.js';
  import { ringStain, seedFrom, tornPolygon } from './lib/sheaf.js';

  let { initial = null } = $props();
  // svelte-ignore state_referenced_locally
  init(initial);

  const Page = $derived(pages[app.page] ?? NotFound);
  const tear = $derived(tornPolygon(seedFrom(app.page ?? 'page')));
  const ring = $derived(ringStain(seedFrom(`page:${app.page ?? 'page'}`)));
  let menu = $state();

  onMount(() => {
    const uninstall = installGlobalHandlers();
    if (!initial) refresh();
    // fetch the 3D dice in the background so the first roll needn't wait
    const idle = window.requestIdleCallback ?? ((fn) => setTimeout(fn, 1500));
    idle(() => warmUp());
    return uninstall;
  });
</script>

<div class="glow" aria-hidden="true"></div>
<header class="plaque">
  <a class="brass" href="/">AOSE Character Builder</a>
  <nav>
    {#snippet links()}
      <a href="/" class={['index', 'sheet', 'wizard'].includes(app.page) ? 'on' : null}>Characters</a>
      <!-- campaigns exist only when hosted (signed in); never a dead link locally -->
      {#if app.session.uid}<a href="/campaigns" class={app.page?.startsWith('campaigns/') ? 'on' : null}>Campaigns</a>{/if}
      <a href="/settings" class={app.page === 'settings' ? 'on' : null}>Settings</a>
      {#if app.session.uid}
        <!-- the username, never the email; none yet only on /welcome -->
        <a href="/logout" class="logout-link">Sign out{#if app.session.username} <span class="who">({app.session.username})</span>{/if}</a>
      {/if}
    {/snippet}
    {@render links()}
    <DiceToggle />
    <details class="menu" bind:this={menu}>
      <summary aria-label="Menu"><span class="burger" aria-hidden="true"></span></summary>
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
      <div class="menu-list parch" onclick={() => (menu.open = false)}>{@render links()}</div>
    </details>
  </nav>
</header>
<div class={['page-lay', (['sheet', 'index', 'welcome'].includes(app.page) || !pages[app.page]) && 'bare']}>
  <div class="page-paper lay" aria-hidden="true"><div class="parch" style="clip-path:{tear};{ring}"></div></div>
  <main class="page">
    {#key app.pageKey}
      <Page data={app.data} />
    {/key}
  </main>
</div>
<footer class="credits">
  Fonts: Uncial Antiqua, IM Fell English, Alegreya (SIL OFL) · Icons: <a href="https://game-icons.net">game-icons.net</a>
  by Lorc &amp; Delapouite (CC BY 3.0) · Desk: Poly Haven (CC0) · Illustration: Howard Pyle, 1903 (public domain)
</footer>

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
