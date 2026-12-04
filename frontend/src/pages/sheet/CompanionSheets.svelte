<script>
  // Companion cards, laid over the sheaf from their Company row.
  //  • Animals and vehicles: the whole companion on one card — stats, what it
  //    carries (the same InvPane and item overlays as Possessions; an item
  //    opened here returns to this card when it closes), rename, sell/release.
  //  • Retainers: the at-a-glance card for play (HP, AC, THAC0, saves,
  //    loyalty); "Full sheet ☞" opens the retainer's own sheet in place of the
  //    PC's (Sheet.svelte owns that view).
  import { getContext } from 'svelte';
  import Overlay from '../../components/Overlay.svelte';
  import InlineEdit from '../../components/sheaf/InlineEdit.svelte';
  import { signed } from '../../lib/format.js';
  import { app } from '../../lib/state.svelte.js';
  import { closeOverlay } from '../../lib/overlay.svelte.js';
  import HireRetainer from './HireRetainer.svelte';
  import InvPane from './InvPane.svelte';

  let { sheet, characterId } = $props();
  const comp = $derived(sheet.companions);
  const base = $derived(`/character/${characterId}`);
  const view = getContext('companion-view');
  const autoSubmit = (event) => event.currentTarget.form?.requestSubmit();
  const canHire = $derived(sheet.retainer_class_options?.length && comp.retainers.length < comp.max_retainers);
  const groupOf = (kind, id) => sheet.inventory_groups.find((g) => g.kind === kind && g.id === id);
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;

  function openFull(rid) {
    closeOverlay({ restoreFocus: false, back: false });
    view?.open(rid);
  }
  // Selling or releasing is permanent; the server also refuses a loaded carrier.
  function confirmRemove(event, name) {
    const mode = event.submitter?.value;
    const verb = mode === 'drop' ? 'Release' : mode === 'refund' ? 'Refund' : 'Sell';
    if (!confirm(`${verb} ${name}? This cannot be undone.`)) event.preventDefault();
  }
</script>

{#snippet stat(label, value)}
  <div class="mstat"><span class="cap">{label}</span><span class="num">{value}</span></div>
{/snippet}
{#snippet saves(s)}
  <div class="msaves" aria-label="Saving throws">
    {#each [['D', s.death, 'Death'], ['W', s.wands, 'Wands'], ['P', s.paralysis, 'Paralysis'], ['B', s.breath, 'Breath'], ['S', s.spells, 'Spells']] as [k, v, t] (k)}
      <span class="msave" title={t}><span class="cap">{k}</span><span class="circ num">{v}</span></span>
    {/each}
  </div>
{/snippet}
{#snippet stepper(action, label, cur, max)}
  <form method="post" {action} class="mstep">
    <button name="delta" value="-1" class="mstep-b" type="submit" aria-label="{label} down one">−</button>
    <span class="trap small"><span class="num">{cur}<small>/{max}</small></span></span>
    <button name="delta" value="1" class="mstep-b" type="submit" aria-label="{label} up one">+</button>
    <span class="cap mstep-k">{label}</span>
  </form>
{/snippet}
{#snippet hold(kind, id, name, noLoad = false)}
  {@const group = groupOf(kind, id)}
  <div class="sheaf mhold">
    {#if group}
      <InvPane {group} prefix="{kind}-{id}" open={true} meta={sheet.item_meta ?? {}} />
    {/if}
    <p class="hint">{#if noLoad}{name} carries no load: only what it wears.{:else}To load {name}, open any item and <i>Move</i> it to {name}.{/if}</p>
  </div>
{/snippet}
{#snippet remove(kind, c, name)}
  <form method="post" action="{base}/{kind}/remove" class="inline-form mremove" onsubmit={(e) => confirmRemove(e, name)}>
    <input type="hidden" name="instance_id" value={c.instance_id}>
    <button class="gbtn plain" name="mode" value="sell" disabled={c.holds > 0}
            title="Sell at half price">Sell · +{Math.floor(c.cost_gp / 2)} gp</button>
    <button class="gbtn plain" name="mode" value="refund" disabled={c.holds > 0}
            title="Undo a purchase: full price back">Refund · +{c.cost_gp} gp</button>
    <button class="gbtn danger" name="mode" value="drop" disabled={c.holds > 0}
            title="Let it go — no gold back"><span class="gem"></span>Release</button>
  </form>
  {#if c.holds > 0}<p class="hint">Unload {name} first — it still carries {plural(c.holds, 'thing')}.</p>{/if}
{/snippet}

{#each comp.retainers as r (r.id)}
  <Overlay id="modal-companion-{r.id}" class="mini-sheet" data-keep-open label="{r.name} — retainer">
    <div class="ov-head"><h3>{r.name}</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <p class="mdesc"><i>{r.descriptor}</i>{#if r.role} · {r.role}{/if}</p>
      <div class="mrow">
        {@render stepper(`${base}/retainer/${r.id}/hp`, 'Hit points', r.hp_current, r.hp_max)}
        {@render stat('AC', `${r.ac_descending} [${r.ac_ascending}]`)}
        {@render stat('THAC0', r.thac0)}
        {@render stat('Loyalty', r.loyalty)}
      </div>
      {@render saves(r.saves)}
      {#if r.equipped && Object.keys(r.equipped).length}
        <p class="mgear"><span class="cap">Gear</span> {Object.values(r.equipped).join(' · ')}</p>
      {/if}
      <div class="mctl">
        <button type="button" class="gbtn mfull" onclick={() => openFull(r.id)}><span class="gem"></span>Full sheet ☞</button>
        <p class="hint">Experience, levels, loyalty, role and everything {r.name} carries are on the full sheet.</p>
      </div>
    </div>
  </Overlay>
{/each}

{#each comp.animals as a (a.instance_id)}
  <Overlay id="modal-companion-{a.instance_id}" class="mini-sheet" data-keep-open label="{a.name} — animal">
    <div class="ov-head">
      <h3><InlineEdit action="{base}/animal/{a.instance_id}/rename" name="name" value={a.custom_name || a.name} label="name of this {a.species.toLowerCase()}">{a.name}</InlineEdit></h3>
      <button class="x" data-close>×</button>
    </div>
    <div class="ov-body">
      <p class="mdesc"><i>{a.species}</i> · load {a.load_used}{#if a.load_capacity} / {a.load_capacity}{/if} cn</p>
      <div class="mrow">
        {@render stepper(`${base}/animal/${a.instance_id}/hp`, 'Hit points', a.hp_current, a.hp_max)}
        {@render stat('AC', `${a.ac_descending} [${a.ac_ascending}]`)}
        {@render stat('THAC0', `${a.thac0} [${signed(a.attack_bonus)}]`)}
        {@render stat('Move', a.movement)}
        {@render stat('Morale', a.morale)}
      </div>
      {@render saves(a.saves)}
      {#if a.traits?.length}<p class="mgear"><span class="cap">Traits</span> {a.traits.join(' · ')}</p>{/if}
      {@render hold('animal', a.instance_id, a.name, !a.load_capacity)}
      {#if a.armor_options?.length && !a.armor_id}
        <p class="hint">Barding that fits is in your pack: open it and choose <i>Put on {a.name}</i>.</p>
      {/if}
      <div class="mctl">{@render remove('animal', a, a.name)}</div>
    </div>
  </Overlay>
{/each}

{#each comp.vehicles as v (v.instance_id)}
  <Overlay id="modal-companion-{v.instance_id}" class="mini-sheet" data-keep-open label="{v.name} — vehicle">
    <div class="ov-head">
      <h3><InlineEdit action="{base}/vehicle/{v.instance_id}/rename" name="name" value={v.custom_name || v.name} label="name of this {v.kind.toLowerCase()}">{v.name}</InlineEdit></h3>
      <button class="x" data-close>×</button>
    </div>
    <div class="ov-body">
      <p class="mdesc"><i>{v.kind}</i> · cargo {v.cargo_used} / {v.cargo_capacity} cn</p>
      <div class="mrow">
        {@render stepper(`${base}/vehicle/${v.instance_id}/hull`, 'Hull', v.hull_current, v.hull_max)}
        {@render stat('AC', `${v.ac_descending} [${v.ac_ascending}]`)}
        {@render stat('Cargo', `${v.cargo_capacity} cn`)}
        {#if v.required_animals}{@render stat('Draft team', v.required_animals)}{/if}
      </div>
      {#if v.has_extra}
        <form method="post" action="{base}/vehicle/{v.instance_id}/extra-animals" class="inline-form mbard">
          <label class="ctl-label"><input type="checkbox" name="on" value="true" checked={!!v.extra_animals} onchange={autoSubmit}> Double draft team</label>
        </form>
      {/if}
      {@render hold('vehicle', v.instance_id, v.name)}
      <div class="mctl">{@render remove('vehicle', v, v.name)}</div>
    </div>
  </Overlay>
{/each}

<!-- Company at a glance, from the Record's Combat heading: every companion's
     AC and HP/hull stepper in one card for the fight; a name opens that
     companion's own card, which comes back here when it closes. -->
{#if comp.retainers.length + comp.animals.length + comp.vehicles.length}
  <Overlay id="modal-company" class="mini-sheet company-glance" data-keep-open label="Company">
    <div class="ov-head"><h3>Company</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <ul class="cg">
        {#each comp.retainers as r (r.id)}
          {@render glance(r.id, r.name, r.descriptor, `${r.ac_descending} [${r.ac_ascending}]`,
            `${base}/retainer/${r.id}/hp`, 'HP', r.hp_current, r.hp_max, `loyalty ${r.loyalty}`, r.loyalty <= 4)}
        {/each}
        {#each comp.animals as a (a.instance_id)}
          {@render glance(a.instance_id, a.name, a.species, `${a.ac_descending} [${a.ac_ascending}]`,
            `${base}/animal/${a.instance_id}/hp`, 'HP', a.hp_current, a.hp_max, `morale ${a.morale}`, false)}
        {/each}
        {#each comp.vehicles as v (v.instance_id)}
          {@render glance(v.instance_id, v.name, v.kind, `${v.ac_descending} [${v.ac_ascending}]`,
            `${base}/vehicle/${v.instance_id}/hull`, 'Hull', v.hull_current, v.hull_max, '', false)}
        {/each}
      </ul>
    </div>
  </Overlay>
{/if}

{#snippet glance(id, name, what, ac, action, label, cur, max, note, warn)}
  <li class={['cg-row', cur === 0 && 'down']}>
    <button type="button" class="cg-name" data-modal="modal-companion-{id}">{name} <em>{what}</em> ☞</button>
    <span class="cg-ac"><span class="cap">AC</span> <span class="num">{ac}</span></span>
    <form method="post" {action} class="cg-step">
      <button name="delta" value="-1" class="mstep-b" type="submit" aria-label="{name} {label} down one">−</button>
      <span class="num cg-hp">{cur}<small>/{max}</small></span>
      <button name="delta" value="1" class="mstep-b" type="submit" aria-label="{name} {label} up one">+</button>
      <span class="cap">{label}</span>
    </form>
    <span class={['cg-note', warn && 'low']}>{note}</span>
  </li>
{/snippet}

{#if canHire}
  <Overlay id="modal-hire" label="Hire a retainer">
    <div class="ov-head"><h3>Hire a Retainer</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <p class="hint">Up to {comp.max_retainers} (Charisma); {comp.retainers.length} sworn.</p>
      {#key app.dataVersion}<HireRetainer {sheet} {base} bare />{/key}
    </div>
  </Overlay>
{/if}
