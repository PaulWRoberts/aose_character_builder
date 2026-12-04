<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  let { data } = $props();
</script>

<Shell title="{data.character.name} — Campaign sheet">
  <header class="campaign-heading"><h1>{data.character.name}</h1><div class="campaign-actions"><a class="btn" href="/campaigns/{data.campaign_id}">Back to roster</a><a class="btn" href="/campaigns/{data.campaign_id}/characters/{data.assignment_id}?print=1" target="_blank">Print view</a></div><p>Campaign sheet. Personal notes are private to the owner.</p></header>
  {#if data.is_referee && data.unidentified?.length}
    <section class="group campaign-unidentified"><div class="bar">Unidentified magic items</div><div class="gbody">
      <p class="campaign-meta">The player sees these only by the name shown; their bonuses already apply. Identifying reveals the name, description, charges and powers.</p>
      <table><thead><tr><th>Item</th><th>Player sees</th><th>Where</th><th></th></tr></thead><tbody>
        {#each data.unidentified as item (item.instance_id)}
          <tr><td>{item.name}{#if item.count > 1} ×{item.count}{/if}</td><td>{item.disguise}</td><td>{item.owner ? `${item.owner} · ` : ''}{item.location}</td>
            <td><form method="post" action="/campaigns/{data.campaign_id}/characters/{data.assignment_id}/identify"><Token csrf={data.csrf} /><input type="hidden" name="instance_id" value={item.instance_id}><input type="hidden" name="revision" value={data.character.revision}><input type="hidden" name="operation_id" value={item.operation_id}><label class="campaign-inline">Reason<input name="reason" maxlength="2000" placeholder="optional" aria-label="Reason for identifying {item.name}"></label><button class="btn">Identify</button></form></td></tr>
        {/each}
      </tbody></table>
    </div></section>
  {/if}<iframe class="campaign-sheet-frame" title="{data.character.name} read-only character sheet" srcdoc={data.sheet_html}></iframe>
</Shell>
