<script>
  // Pickers for unspent level-up capacity (was _levelup_choices.html).
  let { sheet, characterId } = $props();
</script>

{#each sheet.level_choices as cap, i (i)}
  {#if cap.kind === 'proficiency'}
    <div class="capacity-picker" data-kind="proficiency">
      <div class="subhead">New Weapon Proficiency ({cap.remaining} slot{cap.remaining !== 1 ? 's' : ''})</div>
      {#if sheet.proficiency_weapon_options?.length}
        <form method="post" action="/character/{characterId}/proficiency/add" class="inline-form" data-reset>
          <select name="weapon_id" required>
            {#each sheet.proficiency_weapon_options as w (w.id)}<option value={w.id}>{w.name}</option>{/each}
          </select>
          <label class="small"><input type="checkbox" name="specialise" value="true"> specialise (+1 slot)</label>
          <button class="btn solid" type="submit">Add</button>
        </form>
      {:else}
        <p class="muted">All available weapons are already known. These slots remain unspent.</p>
      {/if}
    </div>
  {/if}
  {#if cap.kind === 'talent'}
    <div class="capacity-picker" data-kind="talent">
      <div class="subhead">New Combat Talent ({cap.remaining} to choose)</div>
      <form method="post" action="/character/{characterId}/talent/add" class="inline-form" data-reset>
        <input type="hidden" name="group_id" value={cap.group_id}>
        <select name="option_id" required>
          {#each sheet.talent_options?.[cap.group_id] ?? [] as o (o.id)}
            <option value={o.id} data-param={o.param ? o.param.kind : undefined}>{o.name}</option>
          {/each}
        </select>
        <input type="text" name="param" placeholder="Enemy type (Slayer) / weapon id (Specialist)">
        <button class="btn solid" type="submit">Add</button>
      </form>
    </div>
  {/if}
{/each}
