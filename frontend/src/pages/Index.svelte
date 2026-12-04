<script>
  // The roster: each character is a small sheaf on the desk. The top card opens
  // the sheet; its gem actions export, share with the campaign, or strike it.
  import DeleteCharacter from '../components/DeleteCharacter.svelte';
  import { ringStain, seedFrom, tornPolygon } from '../lib/sheaf.js';
  let { data } = $props();
  const n = $derived(data.characters.length);
</script>

<svelte:head><title>Characters - AOSE Character Builder</title></svelte:head>

<div class="leafpage roster-page">
  <div class="desk-head">
    <h1>The Roll of Characters</h1>
    <span class="of">{n ? `${n} on the desk` : 'the desk is bare'}</span>
  </div>

  <div class="slip-wrap">
    <div class="parch slip" style="clip-path:{tornPolygon(seedFrom('roster:slip'), { depth: 5 })}">
      <a href="/wizard/new" class="gbtn new-char"><span class="gem"></span>New Character</a>
      <form method="post" action="/import" enctype="multipart/form-data" class="import-form" data-reset>
        <label class="ctl-label">Import a record <input type="file" name="file" accept="application/json" required></label>
        <button type="submit" class="gbtn plain">Import</button>
      </form>
    </div>
  </div>

  {#if n}
    <ul class="roster">
      {#each data.characters as c (c.id)}
        <li class="rcard" data-char={c.id}>
          <div class="rpile" aria-hidden="true"><i></i><i></i></div>
          <div class="rlay">
            <div class="parch rtop" style="clip-path:{tornPolygon(seedFrom(`roster:${c.id}`), { depth: 5 })};{ringStain(seedFrom(`ring:${c.id}`), { r: [30, 44] })}">
              <a class="rname" href="/character/{c.id}"><span class="cap1">{c.name.slice(0, 1)}</span>{c.name.slice(1)}</a>
              <span class="char-meta">{c.class_name}{#if c.separate_race_class} · {c.race_name}{/if}</span>
              <div class="rmarks">
                {#if c.shared}<span class="char-shared" title="Anyone with its address can read this sheet">✓ Shared</span>{/if}
                {#if c.campaign_assignment}
                  {@const a = c.campaign_assignment}
                  <a class="rseal" href="/campaigns/{a.campaign_id}" title="Campaign: {a.name}"><span class="seal"></span><span class="char-meta">{a.name}</span></a>
                {/if}
              </div>
              <div class="ractions">
                <a href="/character/{c.id}/export" class="mini char-export"><span class="gem"></span>Export</a>
                {#if c.campaign_assignment}
                  {@const a = c.campaign_assignment}
                  <form method="post" action="/campaigns/{a.campaign_id}/characters/{a.id}/sharing">
                    <input type="hidden" name="csrf" value={data.campaign_csrf}>
                    <input type="hidden" name="shared" value={a.peer_shared ? '0' : '1'}>
                    <button type="submit" class="mini"><span class="gem"></span>{a.peer_shared ? 'Stop sharing with players' : 'Share with players'}</button>
                  </form>
                {/if}
                <button type="button" class="mini danger char-delete" data-modal="modal-delete-{c.id}"><span class="gem"></span>Strike from the record</button>
              </div>
            </div>
          </div>
        </li>
      {/each}
    </ul>
    {#each data.characters as c (c.id)}<DeleteCharacter id={c.id} name={c.name} />{/each}
  {:else}
    <p class="desk-note">No characters yet. Take up the quill — create one to get started.</p>
  {/if}
</div>
