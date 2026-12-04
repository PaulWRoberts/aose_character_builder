<script>
  // Party award allocation (was award_allocate.html + campaigns.js): grant rows
  // per recipient and live split guidance. The server re-validates everything.
  import { tick } from 'svelte';
  import Shell from './Shell.svelte';
  import Token from './Token.svelte';

  let { data } = $props();
  const recipients = $derived(data.recipients);
  const count = $derived(recipients.length || 1);
  const DENOMS = ['pp', 'gp', 'ep', 'sp', 'cp'];

  let xpMode = $state('each');
  let xpAmount = $state(0);
  let coinMode = $state('each');
  let coins = $state(Object.fromEntries(DENOMS.map((d) => [d, 0])));
  const amount = $derived(Math.max(0, Number(xpAmount) || 0));
  const xpSummary = $derived(xpMode === 'party'
    ? `${Math.floor(amount / count)} base XP each. Assign the remaining ${amount % count} XP below.` : '');
  const coinSummary = $derived(coinMode === 'pool' ? DENOMS.map((d) => {
    const n = Math.max(0, Number(coins[d]) || 0);
    return `${d.toUpperCase()}: ${Math.floor(n / count)} each, ${n % count} left`;
  }).join('; ') : '');

  // Grant rows: recipient id → [{uid, kind}].
  let grants = $state({});
  let seq = 0;
  async function addGrant(id, button) {
    grants[id] = [...(grants[id] ?? []), { uid: ++seq, kind: 'item' }];
    await tick();
    button.parentElement?.querySelector('[data-grants] .campaign-grant:last-child select')?.focus();
  }
  function removeGrant(id, uid) {
    grants[id] = grants[id].filter((g) => g.uid !== uid);
  }
  const shows = (kinds, kind) => kinds.split(' ').includes(kind);
</script>

<Shell title="Allocate party award — {data.campaign.name}">
  <header class="campaign-heading"><h1>Allocate award</h1><p>{data.campaign.name} · {recipients.length} selected characters</p></header>
  <form method="post" action="/campaigns/{data.campaign.id}/awards/preview" class="campaign-award-form" data-award-form data-recipients={recipients.length}><Token csrf={data.csrf} />{#each recipients as recipient (recipient.id)}<input type="hidden" name="recipient" value={recipient.id}>{/each}
    <div class="campaign-columns"><section class="group"><div class="bar">Experience</div><div class="gbody campaign-form"><label>Allocation<select name="xp_mode" bind:value={xpMode}><option value="each">Each selected character</option><option value="party">Party total</option><option value="individual">Individual amounts</option></select></label><label data-xp-common hidden={xpMode === 'individual'}>Base XP<input type="number" name="xp_amount" min="0" max="1000000000" bind:value={xpAmount}></label><p class="campaign-meta">Class division and prime-requisite bonuses apply separately to each character. Level-up remains manual.</p><p data-xp-summary aria-live="polite">{xpSummary}</p></div></section>
      <section class="group"><div class="bar">Coins</div><div class="gbody campaign-form"><label>Allocation<select name="coin_mode" bind:value={coinMode}><option value="each">Per character</option><option value="pool">Total pool</option></select></label><div class="campaign-coin-fields">{#each data.denoms as denom (denom)}<label>{denom.toUpperCase()}<input type="number" name="coin_{denom}" min="0" max="1000000000" bind:value={coins[denom]}></label>{/each}</div><p class="campaign-meta">Denominations stay separate. A pool is divided equally; assign remaining coins below.</p><p data-coin-summary aria-live="polite">{coinSummary}</p></div></section></div>
    {#each recipients as recipient (recipient.id)}
      {@const n = (field) => `grant_${recipient.id}_${field}`}
      <section class="group"><div class="bar">{recipient.name}<span class="meta">{recipient.display_name}</span></div><div class="gbody">
        <div class="campaign-inline"><label data-xp-individual hidden={xpMode !== 'individual'}>Base XP<input type="number" name="xp_{recipient.id}" min="0" value="0"></label><label data-xp-remainder hidden={xpMode !== 'party'}>Extra XP from remainder<input type="number" name="xp_extra_{recipient.id}" min="0" value="0"></label></div>
        <div data-coin-remainder hidden={coinMode !== 'pool'}><p class="campaign-meta">Extra coins from the pool remainder</p><div class="campaign-coin-fields">{#each data.denoms as denom (denom)}<label>{denom.toUpperCase()}<input type="number" name="coin_extra_{denom}_{recipient.id}" min="0" value="0"></label>{/each}</div></div>
        <div data-grants={recipient.id}>
          {#each grants[recipient.id] ?? [] as g (g.uid)}
            <fieldset class="campaign-grant"><legend>Item or treasure</legend><div class="campaign-inline"><label>Kind<select data-field="kind" name={n('kind')} bind:value={g.kind}><option value="item">Equipment / ammunition</option><option value="container">Container</option><option value="magic_item">Magic item</option><option value="enchanted">Enchanted equipment</option><option value="spell_source">Spell book / scroll</option><option value="gem">Gems</option><option value="jewellery">Jewellery</option><option value="possession">Custom possession</option></select></label><label>Quantity<input data-field="quantity" name={n('quantity')} type="number" value="1" min="1" max="1000"></label><label data-kinds="item" hidden={!shows('item', g.kind)}>Count as<select data-field="unit" name={n('unit')}><option value="units">Individual units</option><option value="bundles">Catalog bundles</option></select></label><button type="button" class="btn danger" data-remove-grant onclick={() => removeGrant(recipient.id, g.uid)}>Remove row</button></div>
              <div class="campaign-form"><label data-kinds="item container magic_item" hidden={!shows('item container magic_item', g.kind)}>Catalog item<input data-field="catalog_id" name={n('catalog_id')} list={g.kind === 'magic_item' ? 'campaign-magic' : 'campaign-equipment'} placeholder="Choose an item"></label><label data-kinds="enchanted" hidden={!shows('enchanted', g.kind)}>Base equipment<input data-field="base_id" name={n('base_id')} list="campaign-equipment"></label><label data-kinds="enchanted" hidden={!shows('enchanted', g.kind)}>Enchantment<input data-field="enchantment_id" name={n('enchantment_id')} list="campaign-enchantments"></label><label data-kinds="item magic_item enchanted" hidden={!shows('item magic_item enchanted', g.kind)}>Magic items arrive<select data-field="identified" name={n('identified')}><option value="0">Unidentified</option><option value="1">Identified</option></select></label><label data-kinds="item magic_item enchanted" hidden={!shows('item magic_item enchanted', g.kind)}>Appearance until identified (optional)<input data-field="appearance" name={n('appearance')} maxlength="200" placeholder="a tarnished silver amulet"><small>Shown to the player instead of a generic name such as “Unidentified ring”. Ignored for mundane equipment.</small></label><label data-kinds="spell_source" hidden={!shows('spell_source', g.kind)}>Document<select data-field="source_kind" name={n('source_kind')}><option value="scroll">Scroll</option><option value="spellbook">Spell book</option></select></label><label data-kinds="spell_source" hidden={!shows('spell_source', g.kind)}>Magic<select data-field="caster_type" name={n('caster_type')}><option value="arcane">Arcane</option><option value="divine">Divine</option></select></label><label data-kinds="spell_source" hidden={!shows('spell_source', g.kind)}>Spell IDs, separated by commas<input data-field="spell_ids" name={n('spell_ids')} placeholder="read-magic, sleep"><small>Use the spell catalog below to find IDs. Repeated scroll entries are separate charges.</small></label><label data-kinds="spell_source" hidden={!shows('spell_source', g.kind)}>Document name (optional)<input data-field="name" name={n('name')}></label><label data-kinds="spell_source" hidden={!shows('spell_source', g.kind)}>Language<input data-field="language" name={n('language')} value="Common"></label><label data-kinds="gem jewellery" hidden={!shows('gem jewellery', g.kind)}>Value in GP per piece<input data-field="value" name={n('value')} type="number" min="1" value="100"></label><label data-kinds="gem jewellery" hidden={!shows('gem jewellery', g.kind)}>Description (optional)<input data-field="label" name={n('label')}></label><label data-kinds="possession" hidden={!shows('possession', g.kind)}>Possession description<input data-field="text" name={n('text')} maxlength="500"></label></div></fieldset>
          {/each}
        </div>
        <button type="button" class="btn" data-add-grant={recipient.id} onclick={(e) => addGrant(recipient.id, e.currentTarget)}>Add item or treasure for {recipient.name}</button>
      </div></section>
    {/each}
    <section class="group"><div class="bar">Record</div><div class="gbody campaign-form"><label>Session label (optional)<input name="session_label" maxlength="120" placeholder="Session 12"></label><label>Reason (optional)<textarea name="reason" rows="2" maxlength="2000"></textarea></label><p class="campaign-meta">Awards arrive carried and unequipped. Magic items arrive unidentified unless marked otherwise: their bonuses apply, but their name, charges and powers stay hidden until you identify them from the character's campaign sheet. Treasure does not grant XP automatically.</p><button class="btn dark">Preview exact award</button><a class="btn" href="/campaigns/{data.campaign.id}/awards/new">Change recipients</a></div></section>
  </form>
  <datalist id="campaign-equipment">{#each data.items as item (item.id)}<option value={item.id}>{item.name}{#if item.bundle_count !== undefined && item.bundle_count > 1} (bundle of {item.bundle_count}){/if}</option>{/each}</datalist>
  <datalist id="campaign-magic">{#each data.magic_items as item (item.id)}<option value={item.id}>{item.name}</option>{/each}</datalist>
  <datalist id="campaign-enchantments">{#each data.enchantments as item (item.id)}<option value={item.id}>{item.name_template}</option>{/each}</datalist>
  <datalist id="campaign-spells">{#each data.spells as spell (spell.id)}<option value={spell.id}>{spell.name}</option>{/each}</datalist>
  <details class="group"><summary class="bar">Spell catalog</summary><div class="gbody scroll campaign-spell-catalog"><dl>{#each data.spells as spell (spell.id)}<dt>{spell.name}</dt><dd><code>{spell.id}</code></dd>{/each}</dl></div></details>
</Shell>
