<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  import AwardDetails from './AwardDetails.svelte';
  import { campaignTime } from '../../lib/format.js';
  let { data } = $props();
  const receipt = $derived(data.receipt);
  const heading = $derived(receipt.kind === 'reversal' ? 'Award reversed' : receipt.kind === 'health' ? 'Health receipt' : receipt.kind === 'identify' ? 'Identification receipt' : 'Award receipt');
</script>

<Shell title="Award receipt — AOSE">
  <header class="campaign-heading"><h1>{heading}</h1><p>{campaignTime(receipt.created_at)}{#if receipt.session_label} · {receipt.session_label}{/if} · {receipt.actor}</p>{#if receipt.reason}<p>{receipt.reason}</p>{/if}<p>Only entries you are permitted to see appear here.</p></header>
  <AwardDetails recipients={receipt.recipients} />
  <div class="campaign-actions"><a class="btn" href="/campaigns/{receipt.campaign_id}">Campaign roster</a><a class="btn" href="/campaigns/receipts">My receipts</a></div>
  {#if data.can_reverse}<details class="group"><summary class="bar">Correct this award</summary><div class="gbody"><p>Reversal is available only while every recipient remains assigned and unchanged since this award. Later purchases, damage, spell use, or any other edit prevent reversal.</p><form method="post" action="/campaigns/{receipt.campaign_id}/awards/{receipt.id}/reverse"><Token csrf={data.csrf} /><input type="hidden" name="reversal_id" value={data.reversal_id}><button class="btn danger">Reverse entire award</button></form></div></details>{/if}
</Shell>
