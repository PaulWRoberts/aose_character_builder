<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  let { data } = $props();
</script>

<Shell title="Select award recipients — {data.campaign.name}">
  <header class="campaign-heading"><h1>Award party</h1><p>{data.campaign.name} · Choose recipients</p></header><section class="group"><div class="bar">Who receives this award?</div><div class="gbody"><form method="post" action="/campaigns/{data.campaign.id}/awards/allocate" class="campaign-form"><Token csrf={data.csrf} />{#each data.recipients as recipient (recipient.id)}<label class="campaign-check"><input type="checkbox" name="recipient" value={recipient.id}>{recipient.name} <span class="campaign-meta">{recipient.display_name}</span></label>{:else}<p>Assign characters to the campaign before awarding treasure or XP.</p>{/each}<p class="campaign-meta">Select only the characters taking part. A member's other characters receive nothing.</p><button class="btn dark" disabled={!data.recipients.length}>Allocate award</button><a class="btn" href="/campaigns/{data.campaign.id}">Cancel</a></form></div></section>
</Shell>
