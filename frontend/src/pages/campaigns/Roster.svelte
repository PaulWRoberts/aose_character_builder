<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  import InlineEdit from '../../components/sheaf/InlineEdit.svelte';
  import { campaignTime } from '../../lib/format.js';
  let { data } = $props();
  const campaign = $derived(data.campaign);
  const csrf = $derived(data.csrf);
  const hasOverrides = (row) => row.rules_overrides && Object.keys(row.rules_overrides).length > 0;
</script>

<Shell title="{campaign.name} — AOSE">
  <header class="campaign-heading"><h1>{#if campaign.is_referee && campaign.status === 'active'}<InlineEdit action="/campaigns/{campaign.id}/name" name="name" value={campaign.name} label="Campaign name" extra={{ csrf }} />{:else}{campaign.name}{/if}</h1><div class="campaign-actions"><a class="btn" href="/campaigns/{campaign.id}">Refresh roster</a><a class="btn" href="/campaigns/{campaign.id}/activity">Activity</a><a class="btn" href="/campaigns/{campaign.id}/rules">Rules and content</a>{#if campaign.is_referee && campaign.status === 'active'}<a class="btn dark" href="/campaigns/{campaign.id}/awards/new">Award party</a>{/if}</div></header>
  {#if campaign.status === 'archived'}<p class="campaign-notice">Archived. Characters have been detached; the activity ledger remains available.</p>{/if}
  <section class="group"><div class="bar">Party roster<span class="meta">{data.assignments.length} characters</span></div><div class="gbody">
    {#if data.assignments.length}
      <div class="campaign-table-wrap"><table class="campaign-roster"><thead><tr><th>Character</th><th>Player</th><th>Health</th><th>Sharing &amp; membership</th></tr></thead><tbody>
        {#each data.assignments as row (row.id)}
          <tr><td>{#if row.can_view}<a href="/campaigns/{campaign.id}/characters/{row.id}">{row.name}</a>{:else}<strong>{row.name}</strong>{/if}</td><td>{row.display_name}</td><td>
            {#if row.can_view}<strong class="campaign-hp">{row.hp} / {row.max_hp}</strong>{:else}<span class="campaign-meta">Private</span>{/if}
            {#if row.can_manage}<form method="post" action="/campaigns/{campaign.id}/characters/{row.id}/hp" class="campaign-inline" data-reset><Token {csrf} /><input type="hidden" name="revision" value={row.revision}><input type="hidden" name="operation_id" value={row.operation_id}><label>HP<input type="number" name="amount" min="0" value="1" required aria-label="HP amount for {row.name}"></label><label>Action<select name="action"><option value="damage">Damage</option><option value="heal">Heal</option><option value="set">Set HP</option></select></label><button class="btn">Apply</button></form>{/if}
          </td><td>{#if row.is_owner}<form method="post" action="/campaigns/{campaign.id}/characters/{row.id}/sharing" class="campaign-inline"><Token {csrf} /><input type="hidden" name="shared" value={row.peer_shared ? '0' : '1'}><button class="btn">{row.peer_shared ? 'Stop sharing with players' : 'Share with players'}</button></form>{:else}<span class="campaign-meta">{row.peer_shared ? 'Shared with players' : 'Owner and referee only'}</span>{/if}
            {#if hasOverrides(row)}<span class="tag">Grandfathered choices</span>{/if}
            {#if row.is_owner || campaign.is_referee}<a class="btn danger campaign-inline" href="/campaigns/{campaign.id}/characters/{row.id}/withdraw">{row.is_owner ? 'Review character withdrawal' : 'Review character removal'}</a>{/if}</td></tr>
        {/each}
      </tbody></table></div>
    {:else}<p>No characters assigned.{#if campaign.status === 'active'} Members can add their own characters below.{/if}</p>{/if}
  </div></section>
  {#if campaign.status === 'active'}
    <div class="campaign-columns">
      <section class="group"><div class="bar">Create for this campaign</div><div class="gbody"><form method="post" action="/campaigns/{campaign.id}/characters/new" class="campaign-form"><Token {csrf} />
        <p>Build a new character using the GM's current rules and available content. Existing or imported characters cannot be added.</p>
        <p class="campaign-meta">The character joins automatically on completion, private to you and the GM until you enable player sharing.</p><button class="btn dark">Create a character for this campaign</button></form></div></section>
      <section class="group"><div class="bar">Members</div><div class="gbody"><ul class="campaign-list">{#each data.members as member (member.id)}<li><span>{member.display_name}{#if member.is_referee} <span class="tag">Referee</span>{/if}</span>{#if campaign.is_referee && !member.is_referee}<form method="post" action="/campaigns/{campaign.id}/members/{member.id}/remove"><Token {csrf} /><button class="btn danger">Remove</button></form>{/if}</li>{/each}</ul>
        {#if campaign.is_referee}<form method="post" action="/campaigns/{campaign.id}/invitations"><Token {csrf} /><button class="btn dark">Create invitation</button></form>{:else}<p class="campaign-meta">Leaving withdraws all your characters and ends campaign access. Your award receipts remain available.</p><a class="btn danger" href="/campaigns/{campaign.id}/leave">Review leaving campaign</a>{/if}</div></section>
    </div>
    {#if campaign.is_referee}
      <section class="group"><div class="bar">Join requests</div><div class="gbody"><ul class="campaign-list">
        {#each data.join_requests.filter((e) => e.status === 'pending') as entry (entry.id)}<li><span>{entry.display_name}</span><div class="campaign-actions">{#each ['approve', 'decline'] as decision (decision)}<form method="post" action="/campaigns/{campaign.id}/requests/{entry.id}/{decision}"><Token {csrf} /><button class="btn">{decision === 'approve' ? 'Approve' : 'Decline'}</button></form>{/each}</div></li>
        {:else}<li>No pending requests.</li>{/each}
      </ul></div></section>
      <details class="group"><summary class="bar">Campaign settings</summary><div class="gbody">
        <h2>Invitations</h2><ul class="campaign-list">{#each data.invitations.filter((e) => !e.revoked) as entry (entry.id)}<li><span>Expires {campaignTime(entry.expires_at)}</span><form method="post" action="/campaigns/{campaign.id}/invitations/{entry.id}/revoke"><Token {csrf} /><button class="btn">Revoke</button></form></li>{:else}<li>No active invitations.</li>{/each}</ul>
        <h2>Hand over referee role</h2><p>The nominated member has seven days to accept. You remain referee until then.</p><form method="post" action="/campaigns/{campaign.id}/nominations" class="campaign-inline"><Token {csrf} /><label>New referee<select name="member_id" required>{#each data.members.filter((m) => !m.is_referee) as member (member.id)}<option value={member.id}>{member.display_name}</option>{/each}</select></label><button class="btn">Nominate</button></form>
        <h2>Archive campaign</h2><p>Archiving detaches every character, revokes invitations, and closes the ledger to new actions. This release has no reopen action.</p><form method="post" action="/campaigns/{campaign.id}/archive"><Token {csrf} /><button class="btn danger">Archive campaign</button></form>
      </div></details>
    {/if}
    {#each data.nominations.filter((e) => e.status === 'pending') as entry (entry.id)}<section class="group"><div class="bar">Referee handover</div><div class="gbody"><p>{entry.display_name} is nominated. Expires {campaignTime(entry.expires_at)}.</p><div class="campaign-actions">{#if entry.can_respond}{#each ['accept', 'decline'] as decision (decision)}<form method="post" action="/campaigns/{campaign.id}/nominations/{entry.id}/{decision}"><Token {csrf} /><button class="btn">{decision === 'accept' ? 'Accept' : 'Decline'} nomination</button></form>{/each}{/if}{#if campaign.is_referee}<form method="post" action="/campaigns/{campaign.id}/nominations/{entry.id}/cancel"><Token {csrf} /><button class="btn">Cancel nomination</button></form>{/if}</div></div></section>{/each}
  {/if}
</Shell>
