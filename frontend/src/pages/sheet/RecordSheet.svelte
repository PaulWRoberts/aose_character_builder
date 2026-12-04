<script>
  // Sheet I · The Record: identity, XP, abilities, saves, combat, arms, movement.
  import { payload } from '../../lib/overlay.svelte.js';
  import { signed } from '../../lib/format.js';
  import { toHitRow } from '../../lib/sheaf.js';
  import InlineEdit from '../../components/sheaf/InlineEdit.svelte';

  let { data } = $props();
  const sheet = $derived(data.sheet);
  const base = $derived(`/character/${data.character_id}`);
  const asc = $derived(sheet.use_ascending);
  const cond = 'Conditional — touch to read';
  const SEGS = 20;

  function filled(adv) {
    if (adv.at_max) return SEGS;
    const span = adv.next_threshold - adv.current_threshold;
    if (span <= 0) return 0;
    const r = (adv.current_xp - adv.current_threshold) / span;
    return Math.max(0, Math.min(SEGS, Math.floor(r * SEGS)));
  }
  const abbr = (a) => a.charAt(0) + a.slice(1, 3).toLowerCase();
  const prime = (ab) => ab.table.some((c) => /xp/i.test(c.label));
  const neg = (v) => /^[−-]\d/.test(String(v));
  const rules = $derived(sheet.enabled_optional_rules);
  const multi = $derived(sheet.advancement.length > 1);
  const choices = $derived(sheet.level_choices.reduce((n, c) => n + (c.remaining ?? 1), 0));
  const comp = $derived(sheet.companions);
  const nCompany = $derived(comp ? comp.retainers.length + comp.animals.length + comp.vehicles.length : 0);
  const indiv = $derived(sheet.individual_initiative);
  // Cell labels drop the words the row already says (Spec §4.2 floor: shorter, not smaller).
  const SHORT = { 'Spoken Languages': 'Languages', 'XP Modifier': 'XP', 'NPC Reactions': 'Reactions',
    'Retainers Max': 'Retainers', 'Retainers Loyalty': 'Loyalty' };
  // The DEX initiative modifier only exists under the individual-initiative rule;
  // by the book initiative is a d6 per side.
  const cells = (ab) => ab.table.filter((c) => indiv || !(ab.ability === 'DEX' && c.label === 'Initiative'));
  const dexMissile = $derived.by(() => {
    const v = sheet.abilities.find((a) => a.ability === 'DEX')?.table.find((c) => c.label === 'Missile')?.value;
    const n = v == null || v === 'None' ? 0 : parseInt(String(v).replace('−', '-'), 10) || 0;
    return n;
  });
</script>

{#snippet seal(adv)}
  {#if adv.at_max}
    <span class="levelup max"><span class="seal dull"></span>Max</span>
  {:else if adv.can_level}
    <button type="button" class="levelup live" data-modal="modal-levelup-{adv.class_id}"><span class="seal"></span>Level up → {adv.next_level}</button>
  {:else}
    <span class="levelup" title="The seal breaks once experience reaches the next level"><span class="seal dull"></span>Level up</span>
  {/if}
{/snippet}

<div class="idrow">
    <div class="namebox"><h1 class="cname" style="--len:{[...sheet.name].length}"><InlineEdit action="{base}/name" name="name" value={sheet.name} label="Character name"><span>{sheet.name.charAt(0)}</span>{sheet.name.slice(1)}</InlineEdit></h1></div>
    <div class="f4">
      <div class="f"><span class="k">Class:</span><span class="v">{sheet.advancement.map((a) => a.name).join(' / ')}</span></div>
      <div class="f"><span class="k">Level:</span><span class="v num">{sheet.advancement.map((a) => a.current_level).join(' / ')}</span></div>
      {#if !sheet.race_as_class}<div class="f"><span class="k">Race:</span><span class="v">{sheet.race_name}</span></div>{/if}
      <div class="f"><span class="k">Align.:</span><span class="v">{sheet.alignment}</span></div>
    </div>
    <div class={['xprow', multi && 'multi']}>
      {#if multi}
        <!-- one compact row per class: label · xp of next · pips · prime req. · seal -->
        <div class="xps multi">
          {#each sheet.advancement as adv (adv.class_id)}
            {@const n = filled(adv)}
            <div class="xp-track" data-class={adv.class_id}>
              <span class="k">{adv.name}:</span>
              <span class="xpv"><span class="num">{adv.current_xp.toLocaleString('en-GB')}</span>
                <i class="of">{#if adv.at_max}max.{:else}of {(adv.next_threshold || 0).toLocaleString('en-GB')}{/if}</i></span>
              <div class="xpline" aria-hidden="true">{#each { length: SEGS } as _, i (i)}<i class={i < n ? 'f' : undefined}></i>{/each}</div>
              <i class="pr" title={adv.xp_bonus_pct ? 'Prime-requisite experience adjustment' : undefined}>{#if adv.xp_bonus_pct}{signed(adv.xp_bonus_pct)}% prime req.{/if}</i>
              {@render seal(adv)}
            </div>
          {/each}
        </div>
      {:else}
        <div class="xps">
          {#each sheet.advancement as adv (adv.class_id)}
            {@const n = filled(adv)}
            <div class="xp-track" data-class={adv.class_id}>
              <div class="f"><span class="k">Experience:</span>
                <span class="v"><span class="num">{adv.current_xp.toLocaleString('en-GB')}</span>
                  <i class="of">{#if adv.at_max}maximum level{:else}of {(adv.next_threshold || 0).toLocaleString('en-GB')}{/if}{#if adv.xp_bonus_pct} · <span title="Prime-requisite experience adjustment">{signed(adv.xp_bonus_pct)}% prime req.</span>{/if}</i></span></div>
              <div class="xpline" aria-hidden="true">{#each { length: SEGS } as _, i (i)}<i class={i < n ? 'f' : undefined}></i>{/each}</div>
              {@render seal(adv)}
            </div>
          {/each}
        </div>
      {/if}
      <div class="xpgrant">
        <form method="post" action="{base}/xp" data-reset>
          <input class="ink num" type="number" name="amount" value="100" step="50" aria-label="Experience to grant">
          <button class="mini" type="submit"><span class="gem"></span>Grant</button>
        </form>
        <button type="button" class="mini danger" data-modal="modal-drain">Drain</button>
        {#if choices}
          <button type="button" class="levelup live choices" data-modal="modal-levelchoices" title="Unspent level-up choices">
            <span class="seal"><b>{choices}</b></span>Choices
          </button>
        {/if}
      </div>
    </div>
  <div class="metab">
    <div class="corner">
      <a class="mini" href="{base}/print" target="_blank"><span class="gem"></span>Print</a>
      <a class="mini" href="{base}/pdf"><span class="gem"></span>PDF</a>
      {#if data.sharing_available}<button type="button" class="mini" data-pop="pop-share"><span class="gem"></span>Share</button>{/if}
    </div>
    {#if data.identity.player}<div class="f"><span class="k">Player:</span><span class="v">{data.identity.player}</span></div>{/if}
    {#if data.identity.assigned}
      <div class="f"><span class="k">Campaign:</span><span class="v">{#if data.identity.is_referee && data.campaign_csrf}<InlineEdit action="/campaigns/{data.identity.campaign_id}/name" name="name" value={data.identity.campaign} label="Campaign name" extra={{ csrf: data.campaign_csrf, next: base }} /> <a href="/campaigns/{data.identity.campaign_id}" title="Open campaign">☞</a>{:else}<a href="/campaigns/{data.identity.campaign_id}">{data.identity.campaign} ☞</a>{/if}</span></div>
      <div class="f"><span class="k"></span><span class="v small"><a href="/campaigns/{data.identity.campaign_id}/rules">GM rules &amp; grandfathered choices</a></span></div>
    {:else}
      <div class="f"><span class="k">Campaign:</span><span class="v campaign-free"><InlineEdit action="{base}/campaign" name="campaign" value={data.identity.campaign} label="Campaign" /></span></div>
    {/if}
    <button type="button" class="f hot" data-modal="modal-rules">
      <span class="k">Rules:</span>
      <span class="v">{#if rules.length}{rules[0]}{#if rules.length > 1} · {rules.length - 1} more{/if}{:else}by the book{/if} ☞</span>
    </button>
  </div>
</div>

<hr class="hr">

<div class="core">
  <div>
    <h2 class="sech">Abilities</h2>
    {#each sheet.abilities as ab (ab.ability)}
      {@const row = cells(ab)}
      <div class="abrow">
        <span class="L" title={prime(ab) ? 'Prime requisite' : undefined}>{abbr(ab.ability)}{#if prime(ab)}<sup>✓</sup>{/if}</span>
        <button type="button" class="score num hot" data-modal="modal-ability-{ab.ability}" aria-label="{ab.ability} {ab.score} — breakdown">
          {ab.score}{#if ab.has_conditional}<span class="dag" title={cond}>†</span>{/if}{#if ab.score !== ab.base_score}<sub>{ab.base_score}</sub>{/if}
        </button>
        <div class={['subs', row.length + 1 >= 4 && 'dense']} style="--cells:{row.length + 1}">
          {#each row as c (c.label)}
            <div><span class="cap" title={SHORT[c.label] ? c.label : undefined}>{SHORT[c.label] ?? c.label}</span><span class={['num', neg(c.value) && 'neg', c.value.length > 4 && 'long']}>{c.value === 'None' ? '±0' : c.value}</span></div>
          {/each}
          <button type="button" class="tmp hot" data-pop="pop-temp" data-ability={ab.ability}
                  {@attach payload({ ability: ab.ability, tempDelta: ab.temp_delta })}>
            <span class="cap" title="Temporary adjustment">Temp.</span><span class={['num', ab.temp_delta < 0 && 'neg']}>{ab.temp_delta === 0 ? '—' : signed(ab.temp_delta)}</span>
          </button>
        </div>
      </div>
    {/each}
  </div>

  <div>
    <h2 class="sech">Saving Throws</h2>
    {#each sheet.saves as s (s.name)}
      {@const c = s.lines.some((l) => l.conditional)}
      <button type="button" class="sv" data-modal="modal-save-{s.name}">
        <span class="n">{s.label}{#if c} <span class="dag" title={cond}>†</span>{/if}{#if s.modified !== s.base}<i>base {s.base}</i>{/if}</span>
        <span class="circ num">{s.modified}</span>
      </button>
    {/each}
    {#each sheet.situational_saves as sn, i (i)}
      <div class="hint sit"><span class="dag">†</span> {signed(sn.bonus)} vs {sn.vs} <span class="src">({sn.source})</span></div>
    {/each}
  </div>

  <div class="combat">
    <h2 class="sech">Combat
      <span class="sech-tools">
        {#if nCompany}<button type="button" class="mini" data-modal="modal-company" title="Your company's hit points, at a glance"><span class="gem"></span>Company</button>{/if}
        <button type="button" class="mini" data-modal="modal-rest"><span class="gem"></span>Rest</button>
      </span></h2>
    <div class="vit">
      <button type="button" class="cwrap acw" data-modal="modal-ac">
        <span class="acshield"><span class="num">{asc ? sheet.ac_ascending : sheet.ac_descending}</span></span>
        <span class="cap">Armour class{#if sheet.ac_has_conditional} <span class="dag" title={cond}>†</span>{/if}</span>
        <span class="hint">unarmoured {asc ? sheet.unarmored_ac_ascending : sheet.unarmored_ac_descending}</span>
      </button>
      {#if indiv}
        <button type="button" class="cwrap init" data-modal="modal-init">
          <span class="ring num">{signed(sheet.initiative_modifier)}</span>
          <span class="cap">Initiative{#if sheet.initiative_has_conditional} <span class="dag" title={cond}>†</span>{/if}</span>
          <span class="hint">individual</span>
        </button>
      {:else}
        <div class="cwrap init" title="Initiative is rolled per side on a d6, with no individual modifier">
          <span class="ring num">d6</span>
          <span class="cap">Initiative</span>
          <span class="hint">per side</span>
        </div>
      {/if}
      <button type="button" class="cwrap hpw" data-pop="pop-hp">
        <span class="trap"><span class="num">{sheet.current_hp}<small>/{sheet.max_hp}</small></span></span>
        <span class="cap">Hit points</span>
        <span class="hint">touch to wound or heal</span>
      </button>
    </div>
    {#if sheet.is_dead}<div class="is-dead stamp" role="status">☠ Dead</div>{/if}
  </div>
</div>

<hr class="hr">

<div class="arms">
  <div>
    <table class="weap">
      <thead>
        <tr><th class="l">Weapon in hand</th><th>Dmg</th><th title={asc ? 'Attack bonus' : 'Bonus to the roll'}>Hit</th><th colspan="10" class="span">Roll needed to hit armour class</th></tr>
        <tr class="ac"><td></td><td></td><td></td>{#each toHitRow(sheet.thac0) as c (c.desc)}<td>{asc ? c.asc : c.desc}</td>{/each}</tr>
      </thead>
      <tbody>
        {#each sheet.attacks as atk, i (i)}
          {@const click = atk.manageable_item_id}
          <tr class={['w', click && 'hot']} data-modal={click ? `modal-item-equipped-${click}` : 'modal-matrix'}>
            <td class="l">{atk.name}{#if atk.count > 1} ×{atk.count}{/if}
              {#if !atk.proficient && sheet.proficiencies}<em class="pen" title="Not proficient">non-prof. {sheet.proficiencies.penalty}</em>{/if}
              {#if atk.specialised}<em>spec.</em>{/if}
              {#if atk.hand === 'main'}<em>primary −2</em>{:else if atk.hand === 'off'}<em>off-hand −4</em>{/if}
              {#if atk.unloaded}<em class="pen">unloaded</em>{:else if atk.loaded_ammo_name}<em>{atk.loaded_ammo_name}</em>{/if}
              {#if atk.range_ft}<em>{atk.range_ft[0]}/{atk.range_ft[1]}/{atk.range_ft[2]}′</em>{/if}
            </td>
            <td class="m">{atk.damage}</td>
            <td class="m">{asc ? signed(atk.to_hit_ascending) : signed(sheet.thac0 - atk.to_hit_thac0)}</td>
            {#each toHitRow(atk.to_hit_thac0) as c (c.desc)}<td class="m">{c.roll}</td>{/each}
          </tr>
        {/each}
        {#each { length: Math.max(0, 3 - sheet.attacks.length) } as _, i (i)}
          <tr class="blank"><td class="l">&nbsp;</td><td></td><td></td>{#each { length: 10 } as _c, j (j)}<td></td>{/each}</tr>
        {/each}
      </tbody>
    </table>
    <div class="under-table">
      <button type="button" class="f hot" data-modal="modal-matrix">
        <span class="k">{asc ? 'Attack:' : 'THAC0:'}</span>
        <span class="v"><span class="num">{asc ? signed(sheet.attack_bonus) : sheet.thac0}</span>{#if sheet.attack_has_conditional} <span class="dag">†</span>{/if} <i class="of">· full matrix ☞</i></span>
      </button>
      <div class="f" title={asc ? 'Attack bonus with missiles: attack + Dexterity' : 'Dexterity bonus to missile rolls'}>
        <span class="k">Missile:</span>
        <span class="v"><span class="num">{signed(asc ? sheet.attack_bonus + dexMissile : dexMissile)}</span></span>
      </div>
    </div>
  </div>
  <div>
    <h2 class="sech small">Movement</h2>
    <table class="mv">
      <tbody>
        <tr><td>Exploring, per turn</td><td class="m">{sheet.movement_base}′</td></tr>
        <tr><td>Encounter, per round</td><td class="m">{sheet.movement_encounter}′</td></tr>
        <tr><td>Overland, per day</td><td class="m">{sheet.movement_overland} mi</td></tr>
        {#if sheet.movement_base === 0}
          <tr><td colspan="2" class="over">Over-encumbered — drop or stash items to move.</td></tr>
        {:else if sheet.encumbrance_table}
          <tr class="hot" data-modal="modal-encumbrance"><td colspan="2" class="hint">{sheet.current_weight_band ?? 'encumbrance'}{#if sheet.carried_weight_cn !== null} · {sheet.carried_weight_cn} cn{/if} ☞</td></tr>
        {/if}
      </tbody>
    </table>
  </div>
</div>
