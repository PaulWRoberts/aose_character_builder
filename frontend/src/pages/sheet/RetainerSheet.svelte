<script>
  // A retainer's own sheaf, laid in place of the PC's (Sheet.svelte owns the
  // switch). Sheets: I · the retainer's Record (identity, service, experience,
  // abilities, saves, combat, arms), II · their Possessions (what they carry —
  // theirs, not the PC's; hand things over with Move) and, for a caster or a
  // retainer with daily abilities, III · their Grimoire (its drawers and modals
  // carry a ret-{id}- id prefix so they never collide with the PC's).
  // Every action posts to the PC's /retainer/{id}/… routes; the 303 back to
  // the PC's sheet re-renders this view in place, since the page is unchanged.
  import Sheaf from '../../components/sheaf/Sheaf.svelte';
  import Ribbon from '../../components/sheaf/Ribbon.svelte';
  import ScrollArea from '../../components/sheaf/ScrollArea.svelte';
  import InlineEdit from '../../components/sheaf/InlineEdit.svelte';
  import InvPane from './InvPane.svelte';
  import GrimoireSheet from './GrimoireSheet.svelte';
  import SpellsDrawer from './SpellsDrawer.svelte';
  import PowersDrawer from './PowersDrawer.svelte';
  import SpellModal from './SpellModal.svelte';
  import InnateModal from './InnateModal.svelte';
  import { signed } from '../../lib/format.js';
  import { toHitRow } from '../../lib/sheaf.js';

  let { data, retainer, onback } = $props();
  const pc = $derived(data.sheet);
  const rs = $derived(retainer.sheet);
  const rid = $derived(retainer.id);
  const base = $derived(`/character/${data.character_id}/retainer/${retainer.id}`);
  const group = $derived(pc.inventory_groups.find((g) => g.kind === 'retainer' && g.id === retainer.id));
  const meta = $derived({ ...(pc.item_meta ?? {}), ...(rs.item_meta ?? {}) });
  const asc = $derived(rs.use_ascending);
  const attacks = $derived(rs.attacks.filter((a) => !a.unarmed || rs.attacks.length === 1));
  const promoteTo = $derived((pc.retainer_class_options ?? []).filter((c) => c.id !== 'normal_human'));
  const idp = $derived(`ret-${retainer.id}-`);
  const spellRows = $derived(rs.spell_lists.flatMap((b) => b.levels.flatMap((l) => l.rows)));
  const magical = $derived(rs.spell_lists.length > 0 || rs.mental_powers.length > 0 || rs.innate_abilities.length > 0);
  const unfilled = $derived(rs.spell_lists.reduce(
    (n, b) => n + b.levels.reduce((m, l) => m + Math.max(0, l.cap - l.used), 0), 0));
  const leaves = $derived([
    { id: 'ret-1', label: 'Their Record' },
    { id: 'ret-2', label: 'Their Possessions' },
    ...(magical ? [{ id: 'ret-3', label: 'Their Grimoire',
      dot: unfilled ? `${unfilled} slot${unfilled === 1 ? '' : 's'} unmemorised` : null }] : []),
  ]);
  const SEGS = 20;

  function filled(adv) {
    if (adv.at_max) return SEGS;
    const span = adv.next_threshold - adv.current_threshold;
    if (span <= 0) return 0;
    return Math.max(0, Math.min(SEGS, Math.floor(((adv.current_xp - adv.current_threshold) / span) * SEGS)));
  }
  const abbr = (a) => a.charAt(0) + a.slice(1, 3).toLowerCase();
  const neg = (v) => /^[−-]\d/.test(String(v));
  const SHORT = { 'Spoken Languages': 'Languages', 'XP Modifier': 'XP', 'NPC Reactions': 'Reactions',
    'Retainers Max': 'Retainers', 'Retainers Loyalty': 'Loyalty' };
  const confirmDismiss = (event) => {
    if (!confirm(`Dismiss ${retainer.name}? Their sheet and everything they carry go with them.`)) event.preventDefault();
  };
</script>

{#snippet strip(title)}
  <div class="strip ret-strip">
    <h1>{retainer.name}</h1>
    <span class="of">{title} · retainer of <b>{pc.name}</b></span>
    <span class="r"><button type="button" class="mini" onclick={onback}><span class="gem"></span>☜ Back to {pc.name}</button></span>
  </div>
{/snippet}

{#snippet record()}
  {@render strip('Record')}
  <div class="ret-id">
    <div class="f4">
      <div class="f"><span class="k">Class:</span><span class="v">{retainer.descriptor}</span></div>
      {#if !rs.race_as_class}<div class="f"><span class="k">Race:</span><span class="v">{rs.race_name}</span></div>{/if}
      <div class="f"><span class="k">Align.:</span><span class="v">{rs.alignment}</span></div>
      <div class="f"><span class="k">Role:</span><span class="v"><InlineEdit action="{base}/role" name="role" value={retainer.role} label="Role" /></span></div>
      <div class="f"><span class="k">Loyalty:</span><span class={['v', 'num', retainer.loyalty <= 4 && 'loy-low']}><InlineEdit action="{base}/loyalty" name="value" value={String(retainer.loyalty)} label="Loyalty" /></span></div>
    </div>
    <div class="xprow">
      <div class="xps">
      {#each rs.advancement as adv (adv.class_id)}
        {@const n = filled(adv)}
        <div class="xp-track" data-class={adv.class_id}>
          <div class="f"><span class="k">Experience:</span>
            <span class="v"><span class="num">{adv.current_xp.toLocaleString('en-GB')}</span>
              <i class="of">{#if adv.at_max}maximum level{:else}of {(adv.next_threshold || 0).toLocaleString('en-GB')}{/if}</i></span></div>
          <div class="xpline" aria-hidden="true">{#each { length: SEGS } as _, i (i)}<i class={i < n ? 'f' : undefined}></i>{/each}</div>
          {#if retainer.is_normal_human}
            <span class="levelup" title="A normal human gains a class on reaching level 1"><span class="seal dull"></span>0-level</span>
          {:else if adv.at_max}
            <span class="levelup max"><span class="seal dull"></span>Max</span>
          {:else if adv.can_level}
            <form method="post" action="{base}/levelup" class="ret-lvl">
              <input type="hidden" name="class_id" value={adv.class_id}>
              <button type="submit" class="levelup live"><span class="seal"></span>Level up → {adv.next_level}</button>
            </form>
          {:else}
            <span class="levelup" title="The seal breaks once experience reaches the next level"><span class="seal dull"></span>Level up</span>
          {/if}
        </div>
      {/each}
      </div>
      <div class="xpgrant">
        <form method="post" action="{base}/xp" data-reset>
          <input class="ink num" type="number" name="amount" value="100" step="50" aria-label="Experience to grant">
          <button class="mini" type="submit" title="A retainer's share of experience is halved"><span class="gem"></span>Grant (½)</button>
        </form>
        {#if retainer.is_normal_human && promoteTo.length}
          <form method="post" action="{base}/promote" class="inline-form ret-promote">
            <select name="class_id" aria-label="Class to promote to">
              {#each promoteTo as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
            </select>
            <button class="mini" type="submit"><span class="gem"></span>Promote</button>
          </form>
        {/if}
      </div>
    </div>
  </div>

  <hr class="hr">

  <div class="core">
    <div>
      <h2 class="sech">Abilities</h2>
      {#each rs.abilities as ab (ab.ability)}
        <div class="abrow">
          <span class="L">{abbr(ab.ability)}</span>
          <span class="score num">{ab.score}</span>
          <div class={['subs', ab.table.length >= 4 && 'dense']} style="--cells:{ab.table.length}">
            {#each ab.table as c (c.label)}
              <div><span class="cap" title={SHORT[c.label] ? c.label : undefined}>{SHORT[c.label] ?? c.label}</span><span class={['num', neg(c.value) && 'neg', c.value.length > 4 && 'long']}>{c.value === 'None' ? '±0' : c.value}</span></div>
            {/each}
          </div>
        </div>
      {/each}
    </div>

    <div>
      <h2 class="sech">Saving Throws</h2>
      {#each rs.saves as s (s.name)}
        <div class="sv"><span class="n">{s.label}{#if s.modified !== s.base}<i>base {s.base}</i>{/if}</span><span class="circ num">{s.modified}</span></div>
      {/each}
    </div>

    <div class="combat">
      <h2 class="sech">Combat</h2>
      <div class="vit">
        <div class="cwrap acw">
          <span class="acshield"><span class="num">{asc ? rs.ac_ascending : rs.ac_descending}</span></span>
          <span class="cap">Armour class</span>
          <span class="hint">unarmoured {asc ? rs.unarmored_ac_ascending : rs.unarmored_ac_descending}</span>
        </div>
        <form method="post" action="{base}/hp" class="cwrap hpw ret-hp">
          <span class="ret-hp-row">
            <button name="delta" value="-1" class="mstep-b" type="submit" aria-label="Wound one">−</button>
            <span class="trap"><span class="num">{rs.current_hp}<small>/{rs.max_hp}</small></span></span>
            <button name="delta" value="1" class="mstep-b" type="submit" aria-label="Heal one">+</button>
          </span>
          <span class="cap">Hit points</span>
        </form>
      </div>
      {#if rs.is_dead}<div class="is-dead stamp" role="status">☠ Dead</div>{/if}
    </div>
  </div>

  <hr class="hr">

  <div class="arms">
    <div>
      <table class="weap">
        <thead>
          <tr><th class="l">Weapon in hand</th><th>Dmg</th><th title={asc ? 'Attack bonus' : 'Bonus to the roll'}>Hit</th><th colspan="10" class="span">Roll needed to hit armour class</th></tr>
          <tr class="ac"><td></td><td></td><td></td>{#each toHitRow(rs.thac0) as c (c.desc)}<td>{asc ? c.asc : c.desc}</td>{/each}</tr>
        </thead>
        <tbody>
          {#each attacks as atk, i (i)}
            {@const click = atk.manageable_item_id}
            <tr class={['w', click && 'hot']} data-modal={click ? `modal-item-retainer-${rid}-eq-${click}` : undefined}>
              <td class="l">{atk.name}{#if atk.count > 1} ×{atk.count}{/if}
                {#if atk.hand === 'main'}<em>primary −2</em>{:else if atk.hand === 'off'}<em>off-hand −4</em>{/if}
                {#if atk.range_ft}<em>{atk.range_ft[0]}/{atk.range_ft[1]}/{atk.range_ft[2]}′</em>{/if}
              </td>
              <td class="m">{atk.damage}</td>
              <td class="m">{asc ? signed(atk.to_hit_ascending) : signed(rs.thac0 - atk.to_hit_thac0)}</td>
              {#each toHitRow(atk.to_hit_thac0) as c (c.desc)}<td class="m">{c.roll}</td>{/each}
            </tr>
          {/each}
          {#each { length: Math.max(0, 3 - attacks.length) } as _, i (i)}
            <tr class="blank"><td class="l">&nbsp;</td><td></td><td></td>{#each { length: 10 } as _c, j (j)}<td></td>{/each}</tr>
          {/each}
        </tbody>
      </table>
      <div class="under-table">
        <div class="f"><span class="k">{asc ? 'Attack:' : 'THAC0:'}</span><span class="v"><span class="num">{asc ? signed(rs.attack_bonus) : rs.thac0}</span></span></div>
      </div>
    </div>
    <div>
      <h2 class="sech small">Movement</h2>
      <table class="mv">
        <tbody>
          <tr><td>Exploring, per turn</td><td class="m">{rs.movement_base}′</td></tr>
          <tr><td>Encounter, per round</td><td class="m">{rs.movement_encounter}′</td></tr>
          <tr><td>Overland, per day</td><td class="m">{rs.movement_overland} mi</td></tr>
        </tbody>
      </table>
    </div>
  </div>
{/snippet}

{#snippet possessions()}
  {@render strip('Possessions')}
  <div class="cols2">
    <div class="fcol">
      <Ribbon text="Equipment" />
      <ScrollArea style="flex:1" label="{retainer.name}'s equipment">
        <div class="inv-accordion">
          {#if group}<InvPane {group} prefix="retainer-{rid}" open={true} {meta} />{/if}
        </div>
      </ScrollArea>
    </div>
    <div class="fcol">
      <Ribbon text="Their Own" />
      <div class="ret-note">
        <p>What {retainer.name} carries is theirs, not {pc.name}'s: it is not counted in your wealth or your load.</p>
        <p><b>To give</b> them something, open the item on your own sheet and <i>Move</i> it to {retainer.name}.
          <b>To take</b> it back, open it here and <i>Move</i> it to {pc.name}.</p>
        <p>Equipping is the referee's call: a retainer may use any gear you hand them.</p>
      </div>
      <Ribbon text="Service" style="margin-top:14px" />
      <div class="ret-note">
        <p>Loyalty <b class={['num', retainer.loyalty <= 4 && 'loy-low']}>{retainer.loyalty}</b>{#if retainer.role} · {retainer.role}{/if}. Edit both on their Record.</p>
        <form method="post" action="{base}/remove" class="inline-form" onsubmit={confirmDismiss}>
          <button class="gbtn danger" type="submit"><span class="gem"></span>Dismiss {retainer.name}</button>
        </form>
      </div>
    </div>
  </div>
{/snippet}

{#snippet grimoireHead()}
  {@render strip('Grimoire')}
  <p class="hint ret-rest">{retainer.name} rests with {pc.name}: a night's or a day's rest on your sheet refreshes their spells, powers and daily abilities.</p>
{/snippet}

<Sheaf {leaves} key="retainer-{rid}">
  {#snippet page(leaf)}
    {#if leaf.id === 'ret-1'}{@render record()}
    {:else if leaf.id === 'ret-2'}{@render possessions()}
    {:else}<GrimoireSheet sheet={rs} {base} {group} {idp} head={grimoireHead} innate scribe={false} />{/if}
  {/snippet}
</Sheaf>

{#if magical}
  <SpellsDrawer sheet={rs} {base} {idp} />
  {#if rs.mental_powers.length}<PowersDrawer sheet={rs} {base} {idp} />{/if}
  {#each spellRows as row (row.modal_id)}<SpellModal {row} {base} {idp} />{/each}
  {#each rs.innate_abilities as ab (ab.id)}<InnateModal {ab} {base} {idp} />{/each}
{/if}
