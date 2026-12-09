const KEYS = [
  'template',
  'accent',
  'palette',
  'font',
  'photo_size',
  'photo_shape',
  'text_size',
  'spacing',
];

/** Serialize editor design settings for a public /cv/{token}/design link. */
export function designToSearchParams(design) {
  const params = new URLSearchParams();
  if (!design) return params;
  for (const key of KEYS) {
    if (design[key] != null && design[key] !== '') params.set(key, String(design[key]));
  }
  if (design.show_photo != null) params.set('show_photo', design.show_photo ? '1' : '0');
  if (design.sections?.length) params.set('sections', design.sections.join(','));
  return params;
}

export function designedPublicPath(designPath, design) {
  const query = designToSearchParams(design).toString();
  return query ? `${designPath}?${query}` : designPath;
}

export function designQueryString(design) {
  return designToSearchParams(design).toString();
}