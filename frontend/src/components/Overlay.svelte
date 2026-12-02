<script>
  // A drawer / modal / popover panel. Open state is global (lib/overlay.svelte.js);
  // triggers anywhere use data-drawer / data-modal / data-pop="<id>".
  import { overlay } from '../lib/overlay.svelte.js';

  let {
    id,
    kind = 'modal',
    label = '',
    tag = 'div',
    class: extra = '',
    children,
    ...rest
  } = $props();

  const kindClass = $derived(kind === 'pop' ? 'popover' : kind);
</script>

<svelte:element
  this={tag}
  class={['overlay', kindClass, extra, overlay.id === id && 'on']}
  {id}
  role="dialog"
  aria-label={label}
  {...rest}
>
  {@render children?.()}
</svelte:element>
