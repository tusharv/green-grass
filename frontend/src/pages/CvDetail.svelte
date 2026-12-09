<script>
  import { onMount } from 'svelte';
  import CvSheet from '../lib/CvSheet.svelte';
  import DeleteControl from '../lib/DeleteControl.svelte';
  import Icon from '../lib/Icon.svelte';
  import PhotoPicker from '../lib/PhotoPicker.svelte';
  import { navigate } from '../lib/nav.svelte.js';
  import { api } from '../lib/session.svelte.js';
  import { hasStorySections, isEarlyCareer } from '../lib/earlyCareer.js';
  import DesignedCvShare from '../lib/DesignedCvShare.svelte';
  import { designedPublicPath } from '../lib/designQuery.js';
  import { normalizeDesign } from '../lib/designDefaults.js';

  let { id } = $props();
  let cv = $state(null);
  let error = $state('');
  let pending = $state('');
  let copied = $state('');
  let designShareOpen = $state(false);

  onMount(async () => {
    try {
      cv = await api(`/api/cvs/${id}`);
    } catch (err) {
      error = err.message;
    }
  });

  async function removeCv() {
    error = '';
    pending = 'cv';
    try {
      await api(`/api/cvs/${id}`, { method: 'DELETE' });
      navigate('/');
    } catch (err) {
      error = err.message;
      pending = '';
    }
  }

  const publicLinks = $derived.by(() => {
    if (!cv?.public_links) return null;
    const origin = typeof location !== 'undefined' ? location.origin : '';
    const designPath = designedPublicPath(
      cv.public_links.design_path,
      normalizeDesign(cv.profile, cv.public_design),
    );
    return {
      raw: new URL(cv.public_links.raw_path, origin).href,
      design: new URL(designPath, origin).href,
    };
  });

  const shareToken = $derived(cv?.public_links?.design_path?.match(/^\/cv\/([^/]+)\/design$/)?.[1] || '');
  const editorHref = $derived(cv?.versions?.[0]?.id ? `/applications/${cv.versions[0].id}/edit` : '');

  async function copyLink(kind, value) {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      copied = kind;
      setTimeout(() => {
        if (copied === kind) copied = '';
      }, 2000);
    } catch {
      error = 'Select the link and copy it manually.';
    }
  }

  async function removeRole(roleId) {
    error = '';
    pending = `role:${roleId}`;
    try {
      await api(`/api/applications/${roleId}`, { method: 'DELETE' });
      cv = { ...cv, versions: cv.versions.filter((version) => version.id !== roleId) };
    } catch (err) {
      error = err.message;
    } finally {
      pending = '';
    }
  }
</script>

<section class="stack cv-page">
  {#if error}<p class="alert" role="alert">{error}</p>{/if}
  {#if cv}
    <header class="page-head">
      <div>
        <h1>{cv.name}</h1>
        {#if cv.label && cv.label !== cv.name}
          <p class="meta">{cv.label}</p>
        {/if}
      </div>
      <div class="page-actions">
        <a class="button" href="/apply?cv={cv.id}"><Icon name="role" size={16} /> Check a role</a>
        <DeleteControl
          label="Delete {cv.name}"
          message="Delete this CV and every role checked against it?"
          pending={pending === 'cv'}
          ondelete={removeCv}
        />
      </div>
    </header>
    <PhotoPicker
      cvId={cv.id}
      name={cv.name}
      bind:photo={cv.photo}
      github={cv.github}
      hasLinkedin={(cv.profile?.contact?.links || []).some((link) => /linkedin\.com/i.test(link))}
    />
    {#if publicLinks}
      <section class="share-card" aria-labelledby="cv-share-heading">
        <div class="share-card-head">
          <h2 id="cv-share-heading"><Icon name="share" size={18} /> Public CV links</h2>
          <p>Anyone with these links can view your saved CV. They are not tied to a role check. Your assessments and chat stay private.</p>
        </div>
        <div class="share-links">
          <div class="share-row">
            <div>
              <strong>Raw CV</strong>
              <p class="meta">Source profile as an Ivy League sheet</p>
            </div>
            <div class="share-row-actions">
              <a class="button secondary" href={cv.public_links.raw_path} target="_blank" rel="noopener noreferrer">Open</a>
              <button type="button" class="button secondary" onclick={() => copyLink('raw', publicLinks.raw)}>
                <Icon name={copied === 'raw' ? 'ready' : 'copy'} size={15} />
                {copied === 'raw' ? 'Copied' : 'Copy link'}
              </button>
            </div>
          </div>
          <div class="share-row designed-row">
            <div>
              <strong>Designed CV</strong>
              <p class="meta">Pick a template and colours, then copy a link with those settings in the URL.</p>
            </div>
            <div class="share-row-actions">
              <button type="button" class="button primary" onclick={() => (designShareOpen = true)}>
                <Icon name="palette" size={15} /> Customize & share
              </button>
              <a class="button secondary" href={designedPublicPath(cv.public_links.design_path, normalizeDesign(cv.profile, cv.public_design))} target="_blank" rel="noopener noreferrer">Open saved look</a>
            </div>
          </div>
        </div>
      </section>
      <DesignedCvShare
        bind:open={designShareOpen}
        designPath={cv.public_links.design_path}
        token={shareToken}
        profile={cv.profile}
        initialDesign={cv.public_design}
        {editorHref}
      />
    {/if}
    {#if isEarlyCareer(cv.profile) && !hasStorySections(cv.profile)}
      <div class="early-career-card" role="note">
        <p><strong>Intern or first job?</strong> Make sure internships sit under Experience, and add <em>Projects</em> and academic highlights under Education or an <em>Academic achievements</em> section. After you check a role, use <strong>Design and edit CV</strong> to arrange them for employers.</p>
      </div>
    {/if}
    <CvSheet document={cv.profile} logosUrl={`/api/cvs/${id}/logos`} />
    <div class="section-head">
      <h2><Icon name="role" size={18} /> Roles checked</h2>
    </div>
    {#if cv.versions?.length}
      <ul class="desk-list">
        {#each cv.versions as version (version.id)}
          <li class="record">
            <a class="record-main" href="/applications/{version.id}">
              <span class="record-icon {version.suitable ? 'ready' : 'gap'}">
                <Icon name={version.suitable ? 'ready' : 'gap'} />
              </span>
              <span>
                <span class="record-title">{version.role_title}</span>
              </span>
            </a>
            <div class="record-actions">
              {#if version.share_path}
                <a class="button secondary" href={version.share_path}>Employer profile</a>
              {/if}
              <span class="pill {version.suitable ? 'ready' : 'gap'}">
                <Icon name={version.suitable ? 'ready' : 'gap'} size={14} />
                {version.suitable ? 'Ready to send' : 'Gaps to close'}
              </span>
              <span class="score-chip">{version.fit_score}</span>
              <DeleteControl
                label="Delete {version.role_title}"
                message="Delete this role check? The CV stays."
                pending={pending === `role:${version.id}`}
                ondelete={() => removeRole(version.id)}
              />
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <div class="empty-card">
        <span class="record-icon"><Icon name="role" /></span>
        <p>No roles checked yet. Paste one job description to see if this CV is ready.</p>
      </div>
    {/if}
  {/if}
</section>

<style>
  .early-career-card {
    padding: 1rem 1.1rem;
    border-radius: var(--radius-control);
    border: 1px solid #cad6cc;
    background: #eef5f0;
    font-size: 0.92rem;
    line-height: 1.55;
  }
  .early-career-card p { margin: 0; color: var(--ink); }
  .early-career-card strong { font-weight: 600; }
  .share-card {
    padding: 1rem 1.15rem;
    border: 1px solid #dce5df;
    border-radius: var(--radius-control);
    background: #f7faf8;
    display: grid;
    gap: 14px;
  }
  .share-card-head h2 {
    margin: 0;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 1.05rem;
  }
  .share-card-head p {
    margin: 6px 0 0;
    font-size: 0.88rem;
    line-height: 1.5;
    color: var(--muted);
  }
  .share-links {
    display: grid;
    gap: 12px;
  }
  .share-row {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    align-items: center;
    flex-wrap: wrap;
    padding-top: 10px;
    border-top: 1px solid #e2ebe5;
  }
  .share-row:first-child {
    border-top: 0;
    padding-top: 0;
  }
  .designed-row {
    align-items: flex-start;
  }
  .share-row-actions .button.primary {
    background: #245747;
    color: white;
    border-color: #245747;
  }
  .share-row strong {
    font-size: 0.95rem;
  }
  .share-row .meta {
    margin: 4px 0 0;
    font-size: 0.82rem;
  }
  .share-row-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
</style>
