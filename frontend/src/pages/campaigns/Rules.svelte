<script>
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';
  import RulesetFields from '../../components/RulesetFields.svelte';
  import { capitalize } from '../../lib/format.js';
  let { data } = $props();
  const campaign = $derived(data.campaign);
  const label = (name) => data.rule_labels?.[name] ?? capitalize(name.replaceAll('_', ' '));
  const overridden = $derived(data.assignments.filter((r) =>
    r.can_view && r.rules_overrides && Object.keys(r.rules_overrides).length));
</script>

<Shell title="Rules and content — {campaign.name}">
  <header class="campaign-heading"><h1>Rules and content</h1><p>{campaign.name}</p><a class="btn" href="/campaigns/{campaign.id}">Back to roster</a></header>
  <section class="group"><div class="bar">GM campaign policy</div><div class="gbody">
    <p>The GM sets optional rules and available content. Players cannot override these settings for campaign characters.</p>
    <p>New characters use the current policy. Existing choices that would become invalid are grandfathered; their character keeps the necessary compatibility settings. Other rule changes apply immediately. In-progress drafts must restart if the policy changes.</p>
    {#if data.saved}<p role="status">Campaign rules saved.</p>{/if}
    {#if campaign.is_referee && campaign.status === 'active'}<form method="post" action="/campaigns/{campaign.id}/rules"><Token csrf={data.csrf} /><input type="hidden" name="rules_revision" value={campaign.rules_revision}><RulesetFields {data} /><button class="btn dark">Save campaign rules</button></form>
    {:else}<fieldset disabled aria-label="Campaign rules set by the GM"><RulesetFields {data} /></fieldset>{/if}
  </div></section>
  {#each overridden as row (row.id)}
    <section class="group"><div class="bar">{row.name} — grandfathered choices</div><div class="gbody"><p>These GM-controlled settings preserve this character's existing choices.</p><dl>
      {#each Object.entries(row.rules_overrides) as [name, value] (name)}<dt>{label(name)}</dt><dd>{#if value === true}Enabled{:else if value === false}Disabled{:else if name === 'disabled_content'}Existing character content exceptions{:else}{value}{/if}{#if row.grandfather_reasons?.[name]}<p>{row.grandfather_reasons[name]}</p>{/if}</dd>{/each}
    </dl></div></section>
  {/each}
</Shell>
