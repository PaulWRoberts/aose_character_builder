<script>
  // Company on Possessions: retainers, animals and vehicles as ruled lines.
  // Each row lays that companion's card over the sheaf; a retainer's card
  // opens their full sheet, an animal's or vehicle's carries its load.
  let { sheet } = $props();
  const comp = $derived(sheet.companions);
  const nR = $derived(comp.retainers.length);
</script>

<ul class="lines company">
  {#if nR || sheet.retainer_class_options?.length}
    <li class="grp"><span class="cap">Retainers</span>
      <span class="w">{nR} of {comp.max_retainers}{#if nR > comp.max_retainers} · over Charisma limit{:else if nR === comp.max_retainers} · Charisma limit{/if}</span></li>
    {#each comp.retainers as r (r.id)}
      <li data-modal="modal-companion-{r.id}" data-kind="retainer" data-id={r.id}>
        {r.name} <em>{r.descriptor}</em>
        <span class="w">{r.hp_current}/{r.hp_max} hp · <span class={['loy', r.loyalty <= 4 && 'low']}>loyalty {r.loyalty}</span> ☞</span>
      </li>
    {:else}
      <li class="empty">none sworn — Hire ☝ to take one on</li>
    {/each}
  {/if}
  {#if comp.animals.length}
    <li class="grp"><span class="cap">Animals</span><span class="w">carry their own load</span></li>
    {#each comp.animals as a (a.instance_id)}
      <li data-modal="modal-companion-{a.instance_id}" data-kind="animal" data-id={a.instance_id}>
        {a.name} <em>{a.species} · {a.load_used}{#if a.load_capacity} / {a.load_capacity}{/if} cn</em>
        <span class="w">{a.hp_current}/{a.hp_max} hp ☞</span>
      </li>
    {/each}
  {/if}
  {#if comp.vehicles.length}
    <li class="grp"><span class="cap">Vehicles</span><span class="w"></span></li>
    {#each comp.vehicles as v (v.instance_id)}
      <li data-modal="modal-companion-{v.instance_id}" data-kind="vehicle" data-id={v.instance_id}>
        {v.name} <em>{v.kind} · cargo {v.cargo_used}/{v.cargo_capacity} cn</em>
        <span class="w">hull {v.hull_current}/{v.hull_max} ☞</span>
      </li>
    {/each}
  {/if}
  {#if !nR && !sheet.retainer_class_options?.length && !comp.animals.length && !comp.vehicles.length}
    <li class="empty">no company yet — animals and vehicles come from the Shop</li>
  {/if}
</ul>
