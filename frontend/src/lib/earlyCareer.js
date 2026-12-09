/** Profiles with little paid history — interns, students and first-job seekers. */
export function isEarlyCareer(profile) {
  if (!profile) return false;
  const years = Number(profile.years_experience);
  if (Number.isFinite(years) && years < 2) return true;
  const roles = profile.experience || [];
  if (!roles.length) return true;
  const internish = /intern|placement|co-?op|trainee|graduate|volunteer|fellow/i;
  return roles.every((role) => internish.test(`${role.title || ''} ${role.employer || ''}`));
}

export function hasStorySections(profile) {
  if (!profile) return false;
  const custom = (profile.custom_sections || []).some((section) => section.items?.length);
  const highlights = (profile.education || []).some((school) => school.highlights?.length);
  const worked = (profile.experience || []).some((role) => role.bullets?.length);
  return custom || highlights || worked;
}