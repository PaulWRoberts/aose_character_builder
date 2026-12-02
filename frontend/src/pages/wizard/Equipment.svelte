<script>
  // Starting gold, the carried/stashed box with its item modals, and the shop.
  import { setContext } from 'svelte';
  import EquipmentUI from '../../components/EquipmentUI.svelte';
  import InvPane from '../sheet/InvPane.svelte';
  import ItemModal from '../sheet/ItemModal.svelte';
  import ContainerModal from '../sheet/ContainerModal.svelte';

  let { data } = $props();
  const wizUrl = $derived(`/wizard/${data.draft_id}`);
  setContext('inv', {
    get move_targets() { return data.move_targets; },
    get inv_move_url() { return data.inv_move_url; },
    get ammo_url_prefix() { return data.ammo_url_prefix; },
    get character_id() { return data.draft_id; },
  });
  const key = (row) => row.instance_id || row.id;
</script>

<h2>Equipment</h2>

{#if !data.gold_rolled}
  <p class="muted">Roll your starting gold (<strong>3d6 &times; 10 gp</strong>),
     then buy what you need from the shop.</p>
  <form method="post" action="{wizUrl}/equipment/roll-gold" class="inline-form">
    <button type="submit" class="primary">Roll starting gold</button>
  </form>
{:else}
  <p class="muted">
    {#if data.gold_locked}Your starting gold is fixed.{:else}Your starting gold
    can still be re-rolled until you buy something.{/if}
    Buy what you need from the shop below.
  </p>
  {#if !data.gold_locked}
    <form method="post" action="{wizUrl}/equipment/roll-gold" class="inline-form">
      <button type="submit">Re-roll gold</button>
    </form>
  {/if}

  {#if data.inventory_groups?.length}
    <div class="inv-accordion" style="margin-bottom:16px">
      {#each data.inventory_groups as group (group.kind)}
        <InvPane {group} prefix={group.kind} open={group.kind === 'carried'} manageTreasure={false} />
      {/each}
    </div>

    {#each data.inventory_groups as group (group.kind)}
      {#each group.loose as row (key(row))}<ItemModal {row} state={group.kind} idPrefix={group.kind} urlPrefix={data.target_url_prefix} />{/each}
      {#each group.equipped_attacks.filter((r) => r.manageable_item_id) as row (row.manageable_item_id)}
        <ItemModal {row} state="equipped" idPrefix="equipped" urlPrefix={data.target_url_prefix} />
      {/each}
      {#each group.containers as c (c.instance_id)}
        <ContainerModal {c} {group} urlPrefix={wizUrl} />
        {#each c.contents as row (key(row))}
          <ItemModal {row} state="container" idPrefix="container-{c.instance_id}" urlPrefix={data.target_url_prefix} srcId={c.instance_id} />
        {/each}
      {/each}
    {/each}
  {/if}

  <EquipmentUI {data} />

  <form method="post" action="{wizUrl}/equipment" class="step-form">
    <button type="submit" class="primary">Next: Review &rarr;</button>
  </form>
{/if}
