<script>
  import Icon from './Icon.svelte';
  import CompanyLogo from './CompanyLogo.svelte';

  let { document, roleTitle = '', logosUrl = '' } = $props();
  const contact = $derived(document?.contact || {});
  const contacts = $derived.by(() => contactItems(contact));
  const hasSummary = $derived(Boolean(document?.summary));
  const hasExperience = $derived(Boolean(document?.experience?.length));
  const hasSkills = $derived(Boolean(document?.skills?.length));
  const hasEducation = $derived(Boolean(document?.education?.some((school) => school.school || school.credential || school.year || school.highlights?.length)));
  const hasMain = $derived(hasSummary || hasExperience || Boolean(document?.custom_sections?.some(s => s.items.length)));
  const hasSide = $derived(hasSkills || hasEducation);

  function dates(role) {
    return [role.start, role.end].filter(Boolean).join(' - ');
  }

  function contactItems(person) {
    const items = [];
    if (person.email) {
      items.push({ icon: 'mail', label: person.email, href: `mailto:${person.email}` });
    }
    if (person.phone) {
      const dial = person.phone.replace(/[^\d+]/g, '');
      items.push({ icon: 'phone', label: person.phone, href: dial ? `tel:${dial}` : '' });
    }
    if (person.location) {
      items.push({ icon: 'pin', label: person.location, href: '' });
    }
    for (const link of person.links || []) {
      if (!link) continue;
      items.push({ icon: linkIcon(link), label: linkText(link), href: linkHref(link) });
    }
    return items;
  }

  function linkIcon(link) {
    const host = linkHost(link);
    if (host === 'github.com' || host.endsWith('.github.com')) return 'github';
    if (host === 'linkedin.com' || host.endsWith('.linkedin.com')) return 'linkedin';
    return 'link';
  }

  function linkHost(link) {
    try {
      return new URL(linkHref(link)).hostname.toLowerCase();
    } catch {
      return '';
    }
  }

  function linkHref(link) {
    if (/^https?:\/\//i.test(link)) return link;
    if (link.includes('@') && !link.includes('/')) return `mailto:${link}`;
    return `https://${link}`;
  }

  function linkText(link) {
    return link.replace(/^https?:\/\//i, '').replace(/\/$/, '');
  }
</script>

<article class="ivy">
  <header class="ivy-top">
    <h2>{contact.name || 'CV'}</h2>
    {#if roleTitle}<p class="for-role">{roleTitle}</p>{/if}
    {#if contacts.length}
      <address>
        <ul class="contact-row">
          {#each contacts as item, index (index)}
            <li>
              <span class="mark"><Icon name={item.icon} size={13} /></span>
              {#if item.href}
                <a href={item.href}>{item.label}</a>
              {:else}
                <span>{item.label}</span>
              {/if}
            </li>
          {/each}
        </ul>
      </address>
    {/if}
  </header>
  {#if hasMain || hasSide}
    <div class="ivy-grid" class:split={hasMain && hasSide}>
      {#if hasMain}
        <div class="ivy-main">
          {#if hasSummary}
            <section>
              <h3><span class="mark"><Icon name="summary" size={14} /></span> Profile</h3>
              <p class="summary">{document.summary}</p>
            </section>
          {/if}
          {#if hasExperience}
            <section class="experience">
              <h3><span class="mark"><Icon name="role" size={14} /></span> Experience</h3>
              {#each document.experience as role, index (index)}
                <div class="role">
                  <p class="role-line">
                    <strong>{role.title}</strong>
                    {#if dates(role)}<span class="dates">{dates(role)}</span>{/if}
                  </p>
                  {#if role.employer}
                    <p class="employer employer-with-logo">
                      <CompanyLogo company={role.employer} endpoint={logosUrl ? `${logosUrl}/${index}` : ''} />
                      <span>{role.employer}</span>
                    </p>
                  {/if}
                  {#if role.bullets?.length}
                    <ul>
                      {#each role.bullets as bullet, bulletIndex (bulletIndex)}
                        <li>{bullet}</li>
                      {/each}
                    </ul>
                  {/if}
                </div>
              {/each}
            </section>
          {/if}
          {#each document.custom_sections || [] as section (section.id)}
            {#if section.items.length}<section><h3><span class="mark"><Icon name="role" size={14}/></span> {section.title}</h3><ul>{#each section.items as item}<li>{item}</li>{/each}</ul></section>{/if}
          {/each}
        </div>
      {/if}
      {#if hasSide}
        <aside class="ivy-side">
          {#if hasSkills}
            <section>
              <h3><span class="mark"><Icon name="skills" size={14} /></span> Skills</h3>
              <ul class="skills">
                {#each document.skills as skill, index (index)}
                  <li>{skill}</li>
                {/each}
              </ul>
            </section>
          {/if}
          {#if hasEducation}
            <section>
              <h3><span class="mark"><Icon name="education" size={14} /></span> Education</h3>
              {#each document.education as school, index (index)}
                {@const title = school.credential || school.school}
                {#if title || school.year || school.highlights?.length}
                  <div class="school">
                    {#if title || school.year}
                      <p class="school-line">
                        {#if title}<span class="school-title">{title}</span>{/if}
                        {#if school.year}<span class="school-year">{school.year}</span>{/if}
                      </p>
                    {/if}
                    {#if school.credential && school.school}<p class="school-name">{school.school}</p>{/if}
                    {#if school.highlights?.length}
                      <ul>
                        {#each school.highlights as highlight, hi (hi)}
                          <li>{highlight}</li>
                        {/each}
                      </ul>
                    {/if}
                  </div>
                {/if}
              {/each}
            </section>
          {/if}
        </aside>
      {/if}
    </div>
  {/if}
</article>

<style>
  .employer-with-logo { display: flex; align-items: center; gap: 8px; }
</style>
