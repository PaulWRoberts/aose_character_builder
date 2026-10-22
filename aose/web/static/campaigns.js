/* Campaign forms stay server-authoritative; this adds grant rows and allocation guidance. */
(() => {
  'use strict';
  const form = document.querySelector('[data-award-form]');
  function refreshGrant(row) {
    const kind = row.querySelector('[data-field="kind"]').value;
    row.querySelectorAll('[data-kinds]').forEach(el => { el.hidden = !el.dataset.kinds.split(' ').includes(kind); });
    row.querySelector('[data-field="catalog_id"]').setAttribute('list', kind === 'magic_item' ? 'campaign-magic' : 'campaign-equipment');
  }
  document.addEventListener('click', async event => {
    const add = event.target.closest('[data-add-grant]');
    if (add) {
      const id = add.dataset.addGrant;
      const row = document.querySelector('#campaign-grant-template').content.firstElementChild.cloneNode(true);
      row.querySelectorAll('[data-field]').forEach(field => { field.name = `grant_${id}_${field.dataset.field}`; });
      document.querySelector(`[data-grants="${id}"]`).append(row);
      refreshGrant(row);
      row.querySelector('select').focus();
    }
    const remove = event.target.closest('[data-remove-grant]');
    if (remove) remove.closest('.campaign-grant').remove();
    if (event.target.closest('[data-go-back]')) window.history.back();
    const copy = event.target.closest('[data-copy-invitation]');
    if (copy) {
      const input = document.querySelector('[data-invitation-path]');
      input.value = window.location.origin + input.dataset.invitationPath;
      input.select();
      if (navigator.clipboard) { await navigator.clipboard.writeText(input.value); copy.textContent = 'Copied'; }
    }
  });
  document.addEventListener('change', event => {
    if (event.target.matches('[data-field="kind"]')) refreshGrant(event.target.closest('.campaign-grant'));
  });
  if (!form) return;
  function updateAllocation() {
    const count = Number(form.dataset.recipients);
    const xpMode = form.elements.xp_mode.value;
    const amount = Math.max(0, Number(form.elements.xp_amount.value) || 0);
    form.querySelector('[data-xp-common]').hidden = xpMode === 'individual';
    form.querySelectorAll('[data-xp-individual]').forEach(el => { el.hidden = xpMode !== 'individual'; });
    form.querySelectorAll('[data-xp-remainder]').forEach(el => { el.hidden = xpMode !== 'party'; });
    form.querySelector('[data-xp-summary]').textContent = xpMode === 'party'
      ? `${Math.floor(amount / count)} base XP each. Assign the remaining ${amount % count} XP below.` : '';
    const pool = form.elements.coin_mode.value === 'pool';
    form.querySelectorAll('[data-coin-remainder]').forEach(el => { el.hidden = !pool; });
    form.querySelector('[data-coin-summary]').textContent = pool ? ['pp','gp','ep','sp','cp'].map(d => {
      const n = Math.max(0, Number(form.elements[`coin_${d}`].value) || 0);
      return `${d.toUpperCase()}: ${Math.floor(n/count)} each, ${n%count} left`;
    }).join('; ') : '';
  }
  form.addEventListener('input', updateAllocation);
  form.addEventListener('change', updateAllocation);
  updateAllocation();
})();
