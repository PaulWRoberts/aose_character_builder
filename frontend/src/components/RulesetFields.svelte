<script>
  // Shared ruleset form body (settings, wizard rules step, campaign policy):
  // Strict Mode, then one panel per content source with Content checkboxes and
  // the Optional Rules tree. A rule's descendants grey out and switch off while
  // any ancestor is unchecked (was an inline script; now reactive state).
  let { data } = $props();

  // Writable derived: follows the server's ruleset, holds local edits until the
  // next payload replaces it.
  let values = $derived({ ...data.ruleset });

  function set(field, value) {
    values = { ...values, [field]: value };
  }
</script>

{#snippet ruleRow(node, depth, parent, parentOff)}
  {#if node.kind === 'choice'}
    {#each data.choice_groups.filter((g) => g[0] === node.field) as [field, label, options] (field)}
      <div class="rule rule-choice" style="--rule-depth: {depth};" data-rule={field} data-parent={parent || undefined}>
        <span class="rule-name">{label}</span>
        <div class="radio-stack">
          {#each options as [value, optLabel] (value)}
            <label class={['radio-card', values[field] === value && 'selected']}>
              <input type="radio" name={field} {value} checked={values[field] === value}
                     onchange={() => set(field, value)}>
              <span class="radio-label">{optLabel}</span>
            </label>
          {/each}
        </div>
      </div>
    {/each}
  {:else}
    <label class={['rule', parentOff && 'rule-disabled']} style="--rule-depth: {depth};"
           data-rule={node.field} data-parent={parent || undefined}>
      <input type="checkbox" name={node.field} checked={!parentOff && !!values[node.field]}
             disabled={parentOff} onchange={(e) => set(node.field, e.currentTarget.checked)}>
      <span class="rule-body">
        <span class="rule-name">{data.rule_labels[node.field]}</span>
        <span class="rule-desc">{data.rule_descriptions[node.field]}</span>
      </span>
    </label>
    {#each node.children as child (child.field)}
      {@render ruleRow(child, depth + 1, node.field, parentOff || !values[node.field])}
    {/each}
  {/if}
{/snippet}

<fieldset class="rule-group strict-standalone">
  <legend>Strict Mode</legend>
  <label class="rule">
    <input type="checkbox" name="strict_mode" checked={!!values.strict_mode}
           onchange={(e) => set('strict_mode', e.currentTarget.checked)}>
    <span class="rule-body">
      <span class="rule-name">Strict Mode</span>
      <span class="rule-desc">Ability scores, hit points, and starting gold are
        locked after a single roll (a hopeless ability set may always be
        re-rolled). Turn off to allow free re-rolls. This governs how the wizard
        operates and is not a source option.</span>
    </span>
  </label>
</fieldset>

{#each data.panels as panel (panel.source.id)}
  <details class="source-panel" open>
    <summary class="source-panel-summary">
      {panel.source.name}
      {#if panel.source.core}<span class="rule-core" title="Core source">core</span>{/if}
    </summary>

    {#if panel.content_rows.length}
      <fieldset class="rule-group content-group">
        <legend>Content{#if panel.source.id === data.classic_source_id}
          <span class="rule-core" title="Always enabled">locked</span>{/if}</legend>
        {#each panel.content_rows as row (row.field)}
          <label class={['rule', row.locked && 'rule-disabled']}>
            <input type="checkbox" name={row.field} checked={row.enabled} disabled={row.locked}>
            <span class="rule-body">
              <span class="rule-name">{row.label}</span>
            </span>
          </label>
        {/each}
      </fieldset>
    {/if}

    {#if panel.rule_tree.length}
      <fieldset class="rule-group optional-rules-group">
        <legend>Optional Rules</legend>
        {#each panel.rule_tree as node (node.field)}
          {@render ruleRow(node, 0, null, false)}
        {/each}
      </fieldset>
    {/if}
  </details>
{/each}
