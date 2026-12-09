export function matchRoute(full) {
  const url = new URL(full || '/', 'https://jobready.tech');
  const path = url.pathname.replace(/\/+$/, '') || '/';
  const cv = url.searchParams.get('cv');

  if (path === '/login') return { name: 'login', auth: false };
  if (path === '/register') return { name: 'register', auth: false };
  if (path === '/admin') return { name: 'admin', auth: true, admin: true };
  if (path === '/privacy') return { name: 'privacy', auth: false };
  if (path === '/terms') return { name: 'terms', auth: false };
  const sample = path.match(/^\/samples\/(ready|gaps)\/(profile|evaluation)$/);
  if (sample) return { name: sample[2] === 'profile' ? 'sample-profile' : 'sample-evaluation', auth: false, sample: sample[1] };
  if (path === '/cvs/new') return { name: 'upload', auth: true };
  if (path === '/apply') return { name: 'apply', auth: true, cvId: Number(cv || 0) };

  let found = path.match(/^\/cvs\/(\d+)$/);
  if (found) return { name: 'cv', auth: true, id: Number(found[1]) };

  found = path.match(/^\/applications\/(\d+)\/edit$/);
  if (found) return { name: 'editor', auth: true, id: Number(found[1]) };

  found = path.match(/^\/applications\/(\d+)$/);
  if (found) return { name: url.searchParams.get('design') === '1' ? 'editor' : 'result', auth: true, id: Number(found[1]) };

  found = path.match(/^\/profiles\/([A-Za-z0-9_-]+)$/);
  if (found) return { name: 'profile', auth: false, token: found[1] };

  found = path.match(/^\/cv\/([A-Za-z0-9_-]+)\/design$/);
  if (found) return { name: 'public-cv-design', auth: false, token: found[1] };

  found = path.match(/^\/cv\/([A-Za-z0-9_-]+)$/);
  if (found) return { name: 'public-cv', auth: false, token: found[1] };

  if (path === '/') return { name: 'home', auth: false };
  return { name: 'missing', auth: false };
}
