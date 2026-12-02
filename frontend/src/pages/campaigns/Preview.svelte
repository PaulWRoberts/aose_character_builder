<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  import AwardDetails from './AwardDetails.svelte';
  import { campaignTime } from '../../lib/format.js';
  let { data } = $props();
  const preview = $derived(data.preview);
</script>

<Shell title="Preview award — AOSE">
  <header class="campaign-heading"><h1>Preview award</h1><p>{preview.session_label}{#if preview.reason} · {preview.reason}{/if}</p><p>Review every recipient before confirming. This preview expires {campaignTime(preview.expires_at)}.</p></header>
  <AwardDetails recipients={preview.recipients} />
  <form method="post" action="/campaigns/{preview.campaign_id}/awards/{preview.id}/confirm" class="campaign-actions"><Token csrf={data.csrf} /><button class="btn dark">Confirm award</button><a class="btn" href="/campaigns/{preview.campaign_id}/awards/new">Start a new allocation</a><a class="btn" href="/campaigns/{preview.campaign_id}">Cancel</a></form>
</Shell>
