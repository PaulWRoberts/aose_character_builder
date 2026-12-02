<script>
  import Shell from './Shell.svelte';
  let { data } = $props();
</script>

<Shell title="{data.character.name} — Campaign sheet">
  <header class="campaign-heading"><h1>{data.character.name}</h1><div class="campaign-actions"><a class="btn" href="/campaigns/{data.campaign_id}">Back to roster</a><a class="btn" href="/campaigns/{data.campaign_id}/characters/{data.assignment_id}?print=1" target="_blank">Print view</a></div><p>Campaign sheet. Personal notes are private to the owner.</p></header><iframe class="campaign-sheet-frame" title="{data.character.name} read-only character sheet" srcdoc={data.sheet_html}></iframe>
</Shell>
