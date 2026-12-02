<script>
  // Companion mini sheets: one small torn card per retainer, animal and vehicle,
  // laid over the sheaf from its Company row. They carry what the companions
  // payload provides today, and every existing control and route.
  import Overlay from '../../components/Overlay.svelte';
  import { signed } from '../../lib/format.js';
  import { app } from '../../lib/state.svelte.js';
  import HireRetainer from './HireRetainer.svelte';

  let { sheet, characterId } = $props();
  const comp = $derived(sheet.companions);
  const base = $derived(`/character/${characterId}`);
  const autoSubmit = (event) => event.currentTarget.form?.requestSubmit();
  const canHire = $derived(sheet.retainer_class_options?.length && comp.retainers.length < comp.max_retainers);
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
        <form method="post" action="{base}/retainer/{r.id}/loyalty" class="inline-form">
          <label class="ctl-label">Loyalty <input type="number" name="value" value={r.loyalty} style="width:3.5rem"></label>
          <button class="gbtn plain">Set</button>
        </form>
        <form method="post" action="{base}/retainer/{r.id}/role" class="inline-form">
          <label class="ctl-label">Role <input type="text" name="role" value={r.role} placeholder="role"></label>
          <button class="gbtn plain">Save</button>
        </form>
        {#if r.is_normal_human && sheet.retainer_class_options?.length}
          <form method="post" action="{base}/retainer/{r.id}/promote" class="inline-form">
            <label class="ctl-label">Promote
              <select name="class_id">
                {#each sheet.retainer_class_options.filter((c) => c.id !== 'normal_human') as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
              </select>
            </label>
            <button class="gbtn plain">Promote</button>
          </form>
        {/if}
        <form method="post" action="{base}/retainer/{r.id}/remove" class="inline-form">
          <button class="gbtn danger"><span class="gem"></span>Dismiss</button>
        </form>
      </div>
    </div>
  </Overlay>
{/each}

{#each comp.animals as a (a.instance_id)}
  {@const optionIds = (a.armor_options ?? []).map((o) => o[0])}
  <Overlay id="modal-companion-{a.instance_id}" class="mini-sheet" data-keep-open label="{a.name} — animal">
    <div class="ov-head"><h3>{a.name}</h3><button class="x" data-close>×</button></div>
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
      <p class="hint">What it carries is listed under its name on Possessions.</p>
      {#if a.armor_options?.length || a.armor_id}
        <div class="mctl">
          <form method="post" action="{base}/animal/{a.instance_id}/armor" class="inline-form">
            <label class="ctl-label">Barding
              <select name="armor_id" value={a.armor_id ?? ''} onchange={autoSubmit}>
                <option value="">— none —</option>
                {#each a.armor_options ?? [] as [aid, aname] (aid)}<option value={aid}>{aname}</option>{/each}
                {#if a.armor_id && !optionIds.includes(a.armor_id)}<option value={a.armor_id}>{a.armor_id} (worn)</option>{/if}
              </select>
            </label>
          </form>
        </div>
      {/if}
    </div>
  </Overlay>
{/each}

{#each comp.vehicles as v (v.instance_id)}
  <Overlay id="modal-companion-{v.instance_id}" class="mini-sheet" data-keep-open label="{v.name} — vehicle">
    <div class="ov-head"><h3>{v.name}</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <p class="mdesc"><i>{v.kind}</i> · cargo {v.cargo_used} / {v.cargo_capacity} cn</p>
      <div class="mrow">
        {@render stepper(`${base}/vehicle/${v.instance_id}/hull`, 'Hull', v.hull_current, v.hull_max)}
        {@render stat('AC', `${v.ac_descending} [${v.ac_ascending}]`)}
        {@render stat('Cargo', `${v.cargo_capacity} cn`)}
        {#if v.required_animals}{@render stat('Draft team', v.required_animals)}{/if}
      </div>
      <p class="hint">What it carries is listed under its name on Possessions.</p>
      {#if v.has_extra}
        <div class="mctl">
          <form method="post" action="{base}/vehicle/{v.instance_id}/extra-animals" class="inline-form">
            <label class="ctl-label"><input type="checkbox" name="on" value="true" checked={!!v.extra_animals} onchange={autoSubmit}> Double draft team</label>
          </form>
        </div>
      {/if}
    </div>
  </Overlay>
{/each}

{#if canHire}
  <Overlay id="modal-hire" label="Hire a retainer">
    <div class="ov-head"><h3>Hire a Retainer</h3><button class="x" data-close>×</button></div>
    <div class="ov-body">
      <p class="hint">Up to {comp.max_retainers} (Charisma); {comp.retainers.length} sworn.</p>
      {#key app.dataVersion}<HireRetainer {sheet} {base} bare />{/key}
    </div>
  </Overlay>
{/if}
