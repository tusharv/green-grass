export const designTemplates = [
  { id: 'classic', name: 'Classic', note: 'Traditional' },
  { id: 'modern', name: 'Modern', note: 'Two columns' },
  { id: 'creative', name: 'Creative', note: 'Botanical' },
  { id: 'minimal', name: 'Minimal', note: 'Clean & simple' },
];

export const designPalettes = [
  ['forest', 'Forest', '#245747'],
  ['navy', 'Navy', '#203c64'],
  ['plum', 'Plum', '#603c65'],
  ['terracotta', 'Terracotta', '#8b4535'],
  ['slate', 'Slate', '#364454'],
  ['teal', 'Teal', '#15616a'],
];

export const fontOptions = [
  ['serif', 'Classic serif'],
  ['sans', 'Clean sans serif'],
  ['editorial', 'Georgia + Arial'],
  ['humanist', 'Trebuchet'],
  ['book', 'Palatino'],
  ['geometric', 'Verdana'],
  ['mono', 'Courier'],
];

/** Default layout for a source profile (public share has no employer uploads in the URL). */
export function defaultDesign(profile) {
  const custom = (profile?.custom_sections || []).map((section) => section.id);
  return {
    template: 'classic',
    accent: '#245747',
    palette: 'custom',
    font: 'serif',
    photo_size: 'medium',
    photo_shape: 'round',
    text_size: 'medium',
    spacing: 'comfortable',
    show_photo: true,
    company_logos: {},
    sections: ['summary', 'experience', 'skills', 'education', ...custom],
  };
}

export function normalizeDesign(profile, saved) {
  const base = defaultDesign(profile);
  if (!saved || !Object.keys(saved).length) return structuredClone(base);
  const merged = { ...base, ...saved, company_logos: saved.company_logos || {} };
  if (!merged.sections?.length) merged.sections = base.sections;
  const allowed = new Set(base.sections);
  merged.sections = merged.sections.filter((id) => allowed.has(id));
  for (const id of base.sections) {
    if (!merged.sections.includes(id)) merged.sections.push(id);
  }
  return merged;
}