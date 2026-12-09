<script>
  import EditorModal from './EditorModal.svelte';
  import DesignDocument from './DesignDocument.svelte';
  import DesignShareControls from './DesignShareControls.svelte';
  import Icon from './Icon.svelte';
  import { normalizeDesign } from './designDefaults.js';
  import { designedPublicPath, designQueryString } from './designQuery.js';
  import { api } from './session.svelte.js';

  let {
    open = $bindable(false),
    designPath = '',
    token = '',
    profile = null,
    initialDesign = null,
    editorHref = '',
  } = $props();

  let design = $state(null);
  let html = $state('');
  let previewError = $state('');
  let previewing = $state(false);
  let copied = $state(false);
  let seeded = $state(false);
  let requestId = 0;

  const sharePath = $derived(design ? designedPublicPath(designPath, design) : designPath);
  const shareUrl = $derived(
    designPath ? new URL(sharePath, typeof location !== 'undefined' ? location.origin : 'https://jobready.tech').href : '',
  );
  const logoQuery = $derived(design ? designQueryString(design) : '');
  const logosUrl = $derived(token ? `/api/cv-pages/${encodeURIComponent(token)}/logos` : '');

  $effect(() => {
    if (!open) {
      seeded = false;
      return;
    }
    if (!seeded) {
      design = normalizeDesign(profile, initialDesign);
      seeded = true;
    }
  });

  $effect(() => {
    if (!open || !token || !design) return;
    const query = designQueryString(design);
    const current = ++requestId;
    previewing = true;
    previewError = '';
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams(query);
        params.set('view', 'design');
        const body = await api(`/api/cv-pages/${encodeURIComponent(token)}?${params.toString()}`);
        if (current !== requestId) return;
        html = body.design_html || '';
        if (!html) previewError = 'Preview could not be generated.';
      } catch (err) {
        if (current !== requestId) return;
        previewError = err.message;
        html = '';
      } finally {
        if (current === requestId) previewing = false;
      }
    }, 280);
    return () => clearTimeout(timer);
  });

  async function copyLink() {
    if (!shareUrl) return;
    try {
      await navigator.clipboard.writeText(shareUrl);
      copied = true;
      setTimeout(() => { copied = false; }, 2000);
    } catch {
      previewError = 'Select the link and copy it manually.';
    }
  }
</script>

<EditorModal
  bind:open
  title="Designed CV link"
  description="Choose a layout and colours, then copy the link. Anyone who opens it sees this design on your source CV."
  labelId="designed-cv-share-title"
  wide
>
  <div class="layout">
    <div class="tools">
      {#if design}<DesignShareControls bind:design {profile} />{/if}
      <div class="link-box">
        <label>
          Your shareable link
          <input readonly aria-label="Designed CV share link" value={shareUrl} onclick={(event) => event.currentTarget.select()} />
        </label>
        <div class="link-actions">
          <button type="button" class="primary" onclick={copyLink}>
            <Icon name={copied ? 'ready' : 'copy'} size={16} />
            {copied ? 'Link copied' : 'Copy link'}
          </button>
          {#if sharePath}
            <a class="secondary" href={sharePath} target="_blank" rel="noopener noreferrer">
              <Icon name="arrow" size={15} /> Open preview
            </a>
          {/if}
        </div>
        {#if editorHref}
          <p class="hint">
            Employer logos come from your saved editor design.
            <a href={editorHref}>Design and edit CV</a>
            to add or change them.
          </p>
        {:else}
          <p class="hint">Check a role first if you want to upload employer logos in the full editor.</p>
        {/if}
      </div>
    </div>
    <div class="preview">
      <p class="preview-label"><Icon name="eye" size={15} /> Preview</p>
      {#if previewing && !html}
        <p class="loading" role="status">Updating preview…</p>
      {:else if previewError}
        <p class="alert" role="alert">{previewError}</p>
      {:else if html}
        <div class="preview-frame">
          <DesignDocument {html} {logosUrl} {logoQuery} title="Designed CV share preview" />
        </div>
      {:else}
        <p class="loading">Choose settings to preview.</p>
      {/if}
    </div>
  </div>
</EditorModal>

<style>
  .layout {
    display: grid;
    grid-template-columns: 320px minmax(0, 1fr);
    gap: 22px;
    align-items: start;
  }
  .tools {
    display: grid;
    gap: 14px;
    max-height: 70dvh;
    overflow: auto;
    padding-right: 4px;
  }
  .link-box {
    display: grid;
    gap: 10px;
    padding-top: 8px;
    border-top: 1px solid #dce5df;
  }
  .link-box label {
    display: grid;
    gap: 6px;
    font-size: 12px;
    font-weight: 600;
  }
  .link-box input {
    font-size: 11px;
    font-weight: 400;
    width: 100%;
    min-width: 0;
  }
  .link-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .primary,
  .secondary {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    min-height: 40px;
    padding: 9px 14px;
    border-radius: 7px;
    font-size: 13px;
    line-height: 1.2;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
    transform: none;
  }
  .primary {
    background: #245747;
    color: white;
    border: 1px solid #245747;
  }
  .primary:hover,
  .primary:active {
    background: #1c4738;
    color: white;
    transform: none;
  }
  .secondary {
    background: white;
    color: #245747;
    border: 1px solid #cedcd2;
  }
  .secondary:hover,
  .secondary:active {
    background: #edf4ef;
    color: #245747;
    transform: none;
  }
  .hint {
    margin: 0;
    font-size: 11px;
    line-height: 1.5;
    color: var(--muted);
  }
  .preview-label {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 0 0 10px;
    font-size: 12px;
    color: #52675a;
  }
  .preview-frame {
    max-height: 68dvh;
    overflow: auto;
    border: 1px solid #dce5df;
    border-radius: 7px;
    background: #f0f4f1;
  }
  .loading {
    padding: 28px;
    text-align: center;
    font-size: 13px;
    color: var(--muted);
  }
  @media (max-width: 760px) {
    .layout {
      grid-template-columns: 1fr;
    }
    .tools {
      max-height: none;
    }
    .preview-frame {
      max-height: 50dvh;
    }
  }
</style>