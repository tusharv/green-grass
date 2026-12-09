<script>
  import { onMount } from 'svelte';
  import { hasEditorDrafts } from './lib/editorDrafts.js';
  import { followLink, locationState, navigate } from './lib/nav.svelte.js';
  import { matchRoute } from './lib/routes.js';
  import { api, applySessionUser, loadSession, session } from './lib/session.svelte.js';
  import Icon from './lib/Icon.svelte';
  import BrandLogo from './lib/BrandLogo.svelte';
  import Credits from './lib/Credits.svelte';
  import { getInitials } from './lib/user.js';
  import Login from './pages/Login.svelte';
  import Register from './pages/Register.svelte';
  import Dashboard from './pages/Dashboard.svelte';
  import Landing from './pages/Landing.svelte';
  import Upload from './pages/Upload.svelte';
  import CvDetail from './pages/CvDetail.svelte';
  import Apply from './pages/Apply.svelte';
  import Result from './pages/Result.svelte';
  import CvEditor from './pages/CvEditor.svelte';
  import Profile from './pages/Profile.svelte';
  import PublicCv from './pages/PublicCv.svelte';
  import Legal from './pages/Legal.svelte';
  import Admin from './pages/Admin.svelte';
  import SampleEvaluation from './pages/SampleEvaluation.svelte';
  import { getSample } from './lib/samples.js';

  let booted = $state(false);
  const route = $derived(matchRoute(locationState.path));
  const userInitials = $derived(getInitials(session.user?.email));
  const isRealAdmin = $derived(Boolean(session.user?.is_admin && !session.impersonating));

  onMount(async () => {
    const onPop = () => {
      locationState.path = location.pathname + location.search;
    };
    window.addEventListener('popstate', onPop);
    window.addEventListener('click', onMainClick);
    try {
      await loadSession();
    } catch (error) {
      session.ready = true;
    }
    booted = true;
    return () => {
      window.removeEventListener('popstate', onPop);
      window.removeEventListener('click', onMainClick);
    };
  });

  $effect(() => {
    if (!booted || !session.ready) return;
    if (!session.user && route.auth) navigate('/login');
    if (session.user && (route.name === 'login' || route.name === 'register')) navigate('/');
    if (route.admin && session.user && !isRealAdmin) navigate('/');
  });

  function onMainClick(event) {
    const link = event.target instanceof Element ? event.target.closest('a') : null;
    if (!link || !link.href || link.hasAttribute('download') || (link.target && link.target !== '_self')) return;
    const url = new URL(link.href, location.origin);
    if (url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
    if (url.hash && url.pathname === location.pathname && url.search === location.search) return;
    followLink(event, url.pathname + url.search);
  }

  async function signOut() {
    if (hasEditorDrafts() && !window.confirm('Sign out and discard unsaved CV edits?')) return;
    try {
      await api('/api/logout', { method: 'POST' });
    } catch {
      /* The session is cleared locally either way. */
    }
    applySessionUser(null, null);
    navigate('/login');
    await loadSession();
  }

  async function stopImpersonation() {
    try {
      const data = await api('/api/admin/stop-impersonation', { method: 'POST' });
      applySessionUser(data.user, null);
      navigate('/admin');
    } catch (err) {
      session.ready = true;
    }
  }
</script>

<svelte:head>
  <title>{route.name === 'home' && !session.user
    ? 'Job Ready | Show why you fit. One role at a time.'
    : route.name === 'privacy'
      ? 'Privacy | Job Ready'
      : route.name === 'terms'
        ? 'Terms and conditions | Job Ready'
        : route.name === 'sample-evaluation'
          ? `${getSample(route.sample)?.name || 'Sample'} evaluation | Job Ready`
        : 'Job Ready'}</title>
</svelte:head>

<div class="frame" class:editor-frame={route.name === 'editor'} class:bare={route.name === 'profile' || route.name === 'sample-profile' || route.name === 'public-cv' || route.name === 'public-cv-design'} class:landing-frame={route.name === 'home' && !session.user}>
  {#if route.name !== 'profile' && route.name !== 'sample-profile' && route.name !== 'public-cv' && route.name !== 'public-cv-design'}
  <header class="bar">
    <a class="brand-link" href="/" onclick={(event) => followLink(event, '/')}>
      <BrandLogo size={28} />
      <span class="wordmark">Job Ready</span>
    </a>
    <nav>
      {#if session.user}
        <a
          class="desk-link"
          href="/"
          aria-current={route.name === 'home' ? 'page' : undefined}
          onclick={(event) => followLink(event, '/')}
        ><Icon name="desk" size={16} /> Desk</a>
        {#if isRealAdmin}
          <a
            class="desk-link"
            href="/admin"
            aria-current={route.name === 'admin' ? 'page' : undefined}
            onclick={(event) => followLink(event, '/admin')}
          >Admin</a>
        {/if}
        <div class="user-chip" title={session.user.email}>
          <span class="user-avatar" aria-hidden="true">{userInitials}</span>
          <span class="account">{session.user.email}</span>
        </div>
        <button type="button" class="text signout-btn" onclick={signOut}>Sign out</button>
      {:else if route.name !== 'profile' && route.name !== 'public-cv' && route.name !== 'public-cv-design'}
        <a
          class="button secondary"
          href="/login"
          aria-current={route.name === 'login' ? 'page' : undefined}
          onclick={(event) => followLink(event, '/login')}
        ><Icon name="signin" size={16} /> Sign in</a>
        <a
          class="button"
          href="/register"
          aria-current={route.name === 'register' ? 'page' : undefined}
          onclick={(event) => followLink(event, '/register')}
        ><Icon name="account" size={16} /> Create account</a>
      {/if}
    </nav>
  </header>
  {/if}
  {#if session.impersonating}
    <div class="impersonation-banner" role="status">
      <span>Viewing as <strong>{session.impersonating.email}</strong></span>
      <button type="button" class="button secondary" onclick={stopImpersonation}>Exit</button>
    </div>
  {/if}
  <main>
    {#if !booted}
      {#if route.name !== 'profile' && route.name !== 'public-cv' && route.name !== 'public-cv-design'}<p class="hint">Loading…</p>{/if}
    {:else if route.name === 'login'}
      <Login />
    {:else if route.name === 'register'}
      <Register />
    {:else if route.name === 'home' && session.user}
      <Dashboard />
    {:else if route.name === 'home'}
      <Landing />
    {:else if route.auth && !session.user}
      <p class="hint">Loading…</p>
    {:else if route.name === 'admin'}
      {#if isRealAdmin}<Admin />{:else}<p class="hint">Loading…</p>{/if}
    {:else if route.name === 'upload'}
      <Upload />
    {:else if route.name === 'cv'}
      <CvDetail id={route.id} />
    {:else if route.name === 'apply'}
      <Apply cvId={route.cvId} />
    {:else if route.name === 'editor'}
      {#key route.id}<CvEditor id={route.id} />{/key}
    {:else if route.name === 'result'}
      {#key route.id}<Result id={route.id} />{/key}
    {:else if route.name === 'profile'}
      <Profile token={route.token} />
    {:else if route.name === 'public-cv'}
      <PublicCv token={route.token} />
    {:else if route.name === 'public-cv-design'}
      <PublicCv token={route.token} designed />
    {:else if route.name === 'sample-profile'}
      <Profile token={`sample-${route.sample}`} />
    {:else if route.name === 'sample-evaluation'}
      {@const sample = getSample(route.sample)}
      {#if sample}<SampleEvaluation {sample} />{:else}<p class="hint">That sample is unavailable.</p>{/if}
    {:else if route.name === 'privacy' || route.name === 'terms'}
      <Legal page={route.name} />
    {:else}
      <section class="stack narrow">
        <h1>That page is not here</h1>
        <p><a href="/">Back to your CVs</a></p>
      </section>
    {/if}
  </main>
  {#if booted && route.name !== 'profile' && route.name !== 'sample-profile' && route.name !== 'public-cv' && route.name !== 'public-cv-design' && route.name !== 'editor'}
    <Credits quiet={route.name === 'home' && !session.user} />
  {/if}
</div>
