<script>
  // Company: retainers · animals · vehicles (was _companions.html + companions.js).
  import { onMount } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { signed } from '../../lib/format.js';
  import { app } from '../../lib/state.svelte.js';
  import HireRetainer from './HireRetainer.svelte';

  let { sheet, characterId } = $props();
  const comp = $derived(sheet.companions);
  const base = $derived(`/character/${characterId}`);
  const nRetainers = $derived(comp.retainers.length);
  const nAnimals = $derived(comp.animals.length);
  const nVehicles = $derived(comp.vehicles.length);

  // Remember which ledger rows are open, across visits too.
  const KEY = 'aose:companions:open';
  const openRows = new SvelteSet();
  onMount(() => {
    try { for (const id of JSON.parse(localStorage.getItem(KEY) || '[]')) openRows.add(id); } catch { /* ignore */ }
  });
  function toggled(event, id) {
    if (event.currentTarget.open) openRows.add(id); else openRows.delete(id);
    try { localStorage.setItem(KEY, JSON.stringify([...openRows])); } catch { /* ignore */ }
  }
  const stop = (event) => event.stopPropagation();
  const autoSubmit = (event) => event.currentTarget.form?.requestSubmit();

</script>

{#snippet stat(label, value)}
  <div class="cstat"><div class="cstat-k">{label}</div><div class="cstat-v">{value}</div></div>
{/snippet}
{#snippet saves(s)}
  <div class="csaves">
    <div class="csaves-k">Saves — D / W / P / B / S</div>
    <div class="csaves-row">
      <div class="csave"><span>D</span><b>{s.death}</b></div>
      <div class="csave"><span>W</span><b>{s.wands}</b></div>
      <div class="csave"><span>P</span><b>{s.paralysis}</b></div>
      <div class="csave"><span>B</span><b>{s.breath}</b></div>
      <div class="csave"><span>S</span><b>{s.spells}</b></div>
    </div>
  </div>
{/snippet}

<section class="group full companions-group">
  <div class="bar">Company
    <span class="meta">
      {nRetainers} retainer{nRetainers === 1 ? '' : 's'} ·
      {nAnimals} animal{nAnimals === 1 ? '' : 's'} ·
      {nVehicles} vehicle{nVehicles === 1 ? '' : 's'}
    </span>
  </div>

  <div class="gbody scroll" style="max-height:520px">
    {#if comp.retainers.length || sheet.retainer_class_options?.length}
      <div class="cgroup">
        <div class="csubbar">Retainers
          <span class="ccount">{nRetainers} / {comp.max_retainers}</span>
          {#if nRetainers > comp.max_retainers}<span class="tag stamp">over CHA limit</span>{/if}
        </div>

        {#each comp.retainers as r (r.id)}
          <details class="crow" data-kind="retainer" data-id={r.id} open={openRows.has(r.id)} ontoggle={(e) => toggled(e, r.id)}>
            <summary class="crow-sum">
              <span class="crow-chev" aria-hidden="true"></span>
              <span class="crow-name">{r.name}</span>
              <span class="crow-desc">{r.descriptor}</span>
              <span class="crow-loy">
                <span class="crow-loy-k">Loyalty</span>
                <span class={['crow-loy-v', r.loyalty <= 4 && 'low']}>{r.loyalty}</span>
              </span>
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
              <form method="post" action="{base}/retainer/{r.id}/hp" class="crow-step" onclick={stop}>
                <button name="delta" value="-1" class="step-btn" type="submit">−</button>
                <span class="step-val"><i>HP</i>{r.hp_current}/{r.hp_max}</span>
                <button name="delta" value="1" class="step-btn" type="submit">+</button>
              </form>
            </summary>

            <div class="crow-body">
              <div class="cstat-row">
                {@render stat('AC', `${r.ac_descending} [${r.ac_ascending}]`)}
                {@render stat('THAC0', r.thac0)}
                {@render saves(r.saves)}
              </div>
              {#if r.equipped && Object.keys(r.equipped).length}
                <div class="cgear"><span class="cgear-k">Gear</span>
                  {Object.values(r.equipped).join(' · ')}
                </div>
              {/if}
              <div class="crow-ctl">
                <form method="post" action="{base}/retainer/{r.id}/loyalty" class="inline-form">
                  <label class="ctl-label">Loyalty <input type="number" name="value" value={r.loyalty} style="width:3.5rem"></label>
                  <button class="btn">Set</button>
                </form>
                <form method="post" action="{base}/retainer/{r.id}/role" class="inline-form">
                  <label class="ctl-label">Role <input type="text" name="role" value={r.role} placeholder="role"></label>
                  <button class="btn">Save</button>
                </form>
                {#if r.is_normal_human && sheet.retainer_class_options?.length}
                  <form method="post" action="{base}/retainer/{r.id}/promote" class="inline-form">
                    <label class="ctl-label">Promote
                      <select name="class_id">
                        {#each sheet.retainer_class_options.filter((c) => c.id !== 'normal_human') as c (c.id)}<option value={c.id}>{c.name}</option>{/each}
                      </select>
                    </label>
                    <button class="btn">Promote</button>
                  </form>
                {/if}
                <form method="post" action="{base}/retainer/{r.id}/remove" class="inline-form crow-ctl-end">
                  <button class="btn danger">Dismiss</button>
                </form>
              </div>
            </div>
          </details>
        {/each}

        {#if sheet.retainer_class_options?.length && nRetainers < comp.max_retainers}
          {#key app.dataVersion}<HireRetainer {sheet} {base} />{/key}
        {/if}
      </div>
    {/if}

    {#if comp.animals.length}
      <div class="cgroup">
        <div class="csubbar">Animals <span class="ccount">{nAnimals}</span></div>
        {#each comp.animals as a (a.instance_id)}
          {@const optionIds = (a.armor_options ?? []).map((o) => o[0])}
          <details class="crow" data-kind="animal" data-id={a.instance_id} open={openRows.has(a.instance_id)} ontoggle={(e) => toggled(e, a.instance_id)}>
            <summary class="crow-sum">
              <span class="crow-chev" aria-hidden="true"></span>
              <span class="crow-name">{a.name}</span>
              <span class="crow-desc">{a.species}</span>
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
              <form method="post" action="{base}/animal/{a.instance_id}/hp" class="crow-step crow-step-end" onclick={stop}>
                <button name="delta" value="-1" class="step-btn" type="submit">−</button>
                <span class="step-val"><i>HP</i>{a.hp_current}/{a.hp_max}</span>
                <button name="delta" value="1" class="step-btn" type="submit">+</button>
              </form>
            </summary>
            <div class="crow-body">
              <div class="cstat-row">
                {@render stat('AC', `${a.ac_descending} [${a.ac_ascending}]`)}
                {@render stat('THAC0', `${a.thac0} [${signed(a.attack_bonus)}]`)}
                {@render stat('Move', a.movement)}
                {@render stat('Morale', a.morale)}
                {@render saves(a.saves)}
              </div>
              {#if a.traits?.length}
                <div class="cgear"><span class="cgear-k">Traits</span>{a.traits.join(' · ')}</div>
              {/if}
              <div class="crow-ctl">
                {#if a.armor_options?.length || a.armor_id}
                  <form method="post" action="{base}/animal/{a.instance_id}/armor" class="inline-form">
                    <label class="ctl-label">Barding
                      <select name="armor_id" value={a.armor_id ?? ''} onchange={autoSubmit}>
                        <option value="">— none —</option>
                        {#each a.armor_options ?? [] as [aid, aname] (aid)}
                          <option value={aid}>{aname}</option>
                        {/each}
                        {#if a.armor_id && !optionIds.includes(a.armor_id)}
                          <option value={a.armor_id}>{a.armor_id} (worn)</option>
                        {/if}
                      </select>
                    </label>
                  </form>
                {/if}
                <span class="cload">Load {a.load_used}{#if a.load_capacity} / {a.load_capacity}{/if} cn</span>
              </div>
            </div>
          </details>
        {/each}
      </div>
    {/if}

    {#if comp.vehicles.length}
      <div class="cgroup">
        <div class="csubbar">Vehicles <span class="ccount">{nVehicles}</span></div>
        {#each comp.vehicles as v (v.instance_id)}
          <details class="crow" data-kind="vehicle" data-id={v.instance_id} open={openRows.has(v.instance_id)} ontoggle={(e) => toggled(e, v.instance_id)}>
            <summary class="crow-sum">
              <span class="crow-chev" aria-hidden="true"></span>
              <span class="crow-name">{v.name}</span>
              <span class="crow-desc">{v.kind}</span>
              <span class="crow-cargo">Cargo {v.cargo_used}/{v.cargo_capacity} cn</span>
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
              <form method="post" action="{base}/vehicle/{v.instance_id}/hull" class="crow-step" onclick={stop}>
                <button name="delta" value="-1" class="step-btn" type="submit">−</button>
                <span class="step-val"><i>Hull</i>{v.hull_current}/{v.hull_max}</span>
                <button name="delta" value="1" class="step-btn" type="submit">+</button>
              </form>
            </summary>
            <div class="crow-body">
              <div class="cstat-row">
                {@render stat('AC', `${v.ac_descending} [${v.ac_ascending}]`)}
                {@render stat('Hull', v.hull_max)}
                {@render stat('Cargo', `${v.cargo_capacity} cn`)}
                {#if v.required_animals}
                  <div class="cdraft"><div class="cstat-k">Draft team</div><div class="cdraft-v">{v.required_animals}</div></div>
                {/if}
              </div>
              {#if v.has_extra}
                <div class="crow-ctl">
                  <form method="post" action="{base}/vehicle/{v.instance_id}/extra-animals" class="inline-form">
                    <label class="ctl-label"><input type="checkbox" name="on" value="true" checked={!!v.extra_animals} onchange={autoSubmit}> Double draft team</label>
                  </form>
                </div>
              {/if}
            </div>
          </details>
        {/each}
      </div>
    {/if}
  </div>
</section>
