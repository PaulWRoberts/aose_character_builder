<script>
  let { data } = $props();
</script>

<svelte:head><title>Characters - AOSE Character Builder</title></svelte:head>

<section class="panel">
  <div class="panel-header">
    <h1>Characters</h1>
    <a href="/wizard/new" class="button primary">+ New Character</a>
  </div>
  {#if data.characters.length}
    <ul class="character-list">
      {#each data.characters as c (c.id)}
        <li>
          <a href="/character/{c.id}">{c.name}</a>
          <span class="char-meta">{c.class_name}{#if c.separate_race_class} · {c.race_name}{/if}</span>
          {#if c.shared}<span class="char-shared" title="A read-only share link is active">Shared</span>{/if}
          {#if c.campaign_assignment}
            {@const assignment = c.campaign_assignment}
            <span class="char-meta">Campaign: <a href="/campaigns/{assignment.campaign_id}">{assignment.name}</a></span>
            <form method="post" action="/campaigns/{assignment.campaign_id}/characters/{assignment.id}/sharing">
              <input type="hidden" name="csrf" value={data.campaign_csrf}>
              <input type="hidden" name="shared" value={assignment.peer_shared ? '0' : '1'}>
              <button type="submit">{assignment.peer_shared ? 'Stop sharing with players' : 'Share with players'}</button>
            </form>
          {/if}
          <a href="/character/{c.id}/export" class="char-export">Export</a>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="muted">No characters yet. Create one to get started.</p>
  {/if}
  <form method="post" action="/import" enctype="multipart/form-data" class="import-form" data-reset>
    <label>Import character <input type="file" name="file" accept="application/json" required></label>
    <button type="submit">Import</button>
  </form>
</section>
