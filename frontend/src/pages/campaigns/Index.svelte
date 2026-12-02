<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  import RulesetFields from '../../components/RulesetFields.svelte';
  let { data } = $props();
</script>

<Shell title="Campaigns — AOSE">
  <header class="campaign-heading"><h1>Campaigns</h1><p>Your parties, their adventures, and the referee's ledger.</p></header>
  <div class="campaign-columns">
    <section class="group"><div class="bar">Your campaigns</div><div class="gbody">
      {#if data.campaigns.length}
        <ul class="campaign-list">{#each data.campaigns as campaign (campaign.id)}<li><a href="/campaigns/{campaign.id}">{campaign.name}</a><span class="tag">{campaign.status === 'archived' ? 'Archived' : campaign.is_referee ? 'Referee' : 'Player'}</span></li>{/each}</ul>
      {:else}<p>Create a campaign to referee a party, or open an invitation from your referee to request membership.</p>{/if}
    </div></section>
    <section class="group"><div class="bar">Start a campaign</div><div class="gbody">
      <form method="post" action="/campaigns" class="campaign-form"><Token csrf={data.csrf} />
        <label>Campaign name<input name="name" maxlength="120" required autocomplete="off"></label>
        <label>Your name in this campaign<input name="display_name" maxlength="80" required autocomplete="nickname"></label>
        <input type="hidden" name="ruleset_form" value="1"><details><summary>Optional rules and available content</summary><RulesetFields {data} /></details>
        <p class="campaign-meta">You become its referee. Players join after you approve their requests.</p><button class="btn dark">Create campaign</button>
      </form></div></section>
  </div>
</Shell>
