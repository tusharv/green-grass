<script>
  import Avatar from '../lib/Avatar.svelte';
  import CvSheet from '../lib/CvSheet.svelte';
  import DesignDocument from '../lib/DesignDocument.svelte';
  import { locationState } from '../lib/nav.svelte.js';
  import { api } from '../lib/session.svelte.js';

  let { token, designed = false } = $props();
  let page = $state(null);
  let error = $state('');
  let requestId = 0;

  const logoQuery = $derived.by(() => {
    if (!designed) return '';
    const url = new URL(locationState.path, 'https://jobready.tech');
    return url.searchParams.toString();
  });

  const logos = $derived(`/api/cv-pages/${encodeURIComponent(token)}/logos`);

  async function load() {
    const request = ++requestId;
    page = null;
    error = '';
    try {
      let path = `/api/cv-pages/${encodeURIComponent(token)}`;
      if (designed) {
        const url = new URL(locationState.path, 'https://jobready.tech');
        const params = new URLSearchParams(url.search);
        params.set('view', 'design');
        path = `${path}?${params.toString()}`;
      }
      const next = await api(path);
      if (request === requestId) page = next;
    } catch (err) {
      if (request === requestId) error = err.status === 404 ? 'missing' : err.message;
    }
  }

  $effect(() => {
    locationState.path;
    token;
    designed;
    load();
  });
</script>

<svelte:head>
  {#if page}
    <title>{page.name}{designed ? ' — designed CV' : ' — CV'}</title>
  {/if}
  <meta name="robots" content="noindex" />
</svelte:head>

{#if error === 'missing'}
  <section class="missing stack narrow">
    <h1>This CV link is not available</h1>
    <p>The link may be incomplete, or the CV was deleted. Ask the owner for an updated link.</p>
  </section>
{:else if error}
  <p class="alert" role="alert">{error}</p>
{:else if !page}
  <p class="hint" role="status">Loading CV…</p>
{:else if designed && page.design_html}
  <DesignDocument html={page.design_html} {logos} {logoQuery} title={`${page.name} — designed CV`} />
{:else}
  <article class="public-cv stack">
    <header class="public-cv-head">
      {#if page.photo?.url}
        <Avatar name={page.name} url={page.photo.url} class="public-cv-photo" />
      {/if}
      <h1>{page.name}</h1>
    </header>
    <CvSheet document={page.document} {logos} />
  </article>
{/if}

<style>
  .public-cv {
    max-width: 860px;
    margin: 0 auto;
    padding: 32px 20px 48px;
  }
  .public-cv-head {
    display: flex;
    align-items: center;
    gap: 16px;
    margin-bottom: 18px;
  }
  .public-cv-head h1 {
    margin: 0;
    font-size: clamp(28px, 4vw, 36px);
  }
  .missing {
    padding: 48px 20px;
  }
</style>