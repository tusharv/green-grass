"""One escaped, script-free document renderer for profiles, previews and PDFs."""
from html import escape
from urllib.parse import urlsplit
import re
from pathlib import Path

from app.schemas import CvDocument, ResumeDesign
from app.services.design_icons import icon
from app.services.design_decorations import corner_images, theme_background

SCREEN_CSS = Path(__file__).with_name("design_screen.css").read_text()
TEMPLATE_CSS = Path(__file__).with_name("design_templates.css").read_text()


def designed_html(document: CvDocument, design: ResumeDesign, photo: str = '', *, shared_for: str = '') -> str:
    palettes = {
        'forest': ('#245747', '#f1f6f2'), 'navy': ('#203c64', '#f0f4fa'),
        'plum': ('#603c65', '#f7f2f7'), 'terracotta': ('#8b4535', '#faf4ef'),
        'slate': ('#364454', '#f3f5f7'), 'teal': ('#15616a', '#eff7f7'),
    }
    page_color = '#f4f6f8'
    if design.palette in palettes:
        accent, page_color = palettes[design.palette]
        design = design.model_copy(update={'accent': accent})
    photo_size = {'small': 72, 'medium': 112, 'large': 152}[design.photo_size]
    photo_radius = {'round': '50%', 'square': '0', 'rounded': '18%', 'portrait': '40% 40% 16% 16%'}[design.photo_shape]
    corner_top, corner_bottom = corner_images(design.template, design.accent)
    background = theme_background(design.template, design.accent)
    background = background or {
        'images': f'{corner_top},{corner_bottom}', 'position': 'right top,left bottom',
        'screen_size': '340px auto', 'print_size': '85mm auto', 'repeat': 'no-repeat',
    }
    # WeasyPrint positions page backgrounds within the page's content box.
    # Offset into the margins so corner artwork stays at the physical edges.
    print_position = background['position']
    for edge in ('left', 'right', 'top', 'bottom'):
        print_position = print_position.replace(edge, f'{edge} -16mm')
    e = escape
    contact = document.contact
    roles = []
    for index, role in enumerate(document.experience):
        dates = ' – '.join(filter(None, [role.start, role.end]))
        bullets = ''.join(f'<li data-edit-path="experience.{index}.bullets.{i}">{e(b)}</li>' for i, b in enumerate(role.bullets))
        words = [word for word in role.employer.split() if any(ch.isalpha() for ch in word)]
        initials = ''.join(word[0] for word in words[:2]).upper() or '—'
        key = ' '.join(role.employer.lower().split())
        custom = key in design.company_logos
        logo = design.company_logos.get(key, '')
        logo_html = f'<img src="{e(logo, quote=True)}" alt="">' if logo else ''
        badge = f'<span class="company-badge" data-company-index="{index}" data-company-name="{e(role.employer, quote=True)}" data-logo-custom="{str(custom).lower()}" aria-hidden="true">{e(initials)}{logo_html}</span>'
        when = f'<p class="dates">{e(dates)}</p>' if dates else ''
        roles.append(
            f'<div class="role"><div class="role-heading">{badge}<div class="role-body">'
            f'<div class="role-line"><h3 data-edit-path="experience.{index}.title">{e(role.title)}</h3>{when}</div>'
            f'<p class="job-meta" data-edit-path="experience.{index}.employer">{e(role.employer)}</p></div></div><ul>{bullets}</ul></div>'
        )
    schools = []
    for i, s in enumerate(document.education):
        highlights = ''.join(
            f'<li data-edit-path="education.{i}.highlights.{j}">{e(h)}</li>'
            for j, h in enumerate(s.highlights)
        )
        highlight_list = f'<ul class="school-highlights">{highlights}</ul>' if highlights else ''
        schools.append(
            f'<div class="school"><div class="school-line"><strong data-edit-path="education.{i}.credential">{e(s.credential)}</strong>'
            f'<span class="school-year" data-edit-path="education.{i}.year">{e(s.year)}</span></div>'
            f'<p data-edit-path="education.{i}.school">{e(s.school)}</p>{highlight_list}</div>'
        )
    schools = ''.join(schools)
    sections = {
        'summary': ('Profile', f'<p data-edit-path="summary">{e(document.summary)}</p>' if document.summary else ''),
        'experience': ('Experience', ''.join(roles)),
        'skills': ('Skills', '<ul class="skills">'+''.join(f'<li data-edit-path="skills.{i}">{e(s)}</li>' for i, s in enumerate(document.skills))+'</ul>' if document.skills else ''),
        'education': ('Education', schools),
    }
    for i, section in enumerate(document.custom_sections):
        items = ''.join(f'<li data-edit-path="custom_sections.{i}.items.{j}">{e(item)}</li>' for j, item in enumerate(section.items))
        sections[section.id] = (section.title, f'<ul>{items}</ul>' if items else '')
    parts = []
    for name in design.sections:
        if name not in sections:
            continue  # Older public snapshots can lack newly added private sections.
        title, content = sections[name]
        if content:
            parts.append((name, f'<section class="section {name}"><h2>{icon("role" if name == "experience" or name.startswith('custom-') else name)}<span>{e(title)}</span></h2>{content}</section>'))
    split = design.template in ('modern', 'creative')
    if split:
        # Section order applies within each column; long experience stays in the main column.
        main = ''.join(html for name, html in parts if name not in ('skills', 'education'))
        side = ''.join(html for name, html in parts if name in ('skills', 'education'))
        content = f'<div class="columns"><aside>{side}</aside><main>{main}</main></div>'
    else:
        content = '<main>'+''.join(html for _, html in parts)+'</main>'
    font = {'serif':'Georgia, "Liberation Serif", serif', 'sans':'Arial, "Liberation Sans", sans-serif', 'editorial':'Georgia, "Liberation Serif", serif', 'humanist':'"Trebuchet MS", Arial, sans-serif', 'book':'Palatino, "Palatino Linotype", Georgia, serif', 'geometric':'Verdana, Geneva, sans-serif', 'mono':'"Courier New", monospace'}[design.font]
    heading = 'Arial, "Liberation Sans", sans-serif' if design.font == 'editorial' else font
    rgb = [int(design.accent[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    luminance = sum(v * weight for v, weight in zip(linear, [.2126, .7152, .0722]))
    heading_color = design.accent if 1.05 / (luminance + .05) >= 4.5 else '#20252b'
    # Creative uses a light translucent wash; dark text stays readable over it.
    banner_text = '#20252b'
    aside_line = 'rgba(255,255,255,.45)' if banner_text == '#ffffff' else 'rgba(17,17,17,.28)'
    accent_rgb = tuple(int(design.accent[i:i + 2], 16) for i in (1, 3, 5))
    creative_wash = 'rgba(%d,%d,%d,.12)' % accent_rgb
    modern_wash = 'rgba(%d,%d,%d,.14)' % accent_rgb
    modern_line = 'rgba(%d,%d,%d,.32)' % accent_rgb
    size = {'small':10,'medium':11,'large':12}[design.text_size]
    space = {'compact':10,'comfortable':17,'airy':24}[design.spacing]
    safe_photo = photo.startswith('data:image/jpeg;base64,') or bool(re.fullmatch(r'https://github\.com/[A-Za-z0-9-]{1,39}\.png\?size=640', photo))
    image = f'<img class="portrait" src="{e(photo, quote=True)}" alt="">' if design.show_photo and safe_photo else ''
    def link(label, href, symbol="link", compact=""):
        text = (f'<span class="contact-short">{e(compact)}</span><span class="contact-full">{e(label)}</span>' if compact else f'<span>{e(label)}</span>')
        return f'<a href="{e(href, quote=True)}" target="_blank" rel="noopener noreferrer">{icon(symbol)}{text}</a>'
    contact_parts = []
    if contact.email:
        contact_parts.append(link(contact.email, 'mailto:' + contact.email, 'mail'))
    if contact.phone:
        contact_parts.append(link(contact.phone, 'tel:' + re.sub(r'[^0-9+]', '', contact.phone), 'phone'))
    if contact.location:
        contact_parts.append(f'<span class="location">{icon("pin")}<span>{e(contact.location)}</span></span>')
    for value in contact.links:
        href = value if '://' in value else 'https://' + value
        try:
            parsed = urlsplit(href)
            safe = parsed.scheme in ('https', 'http') and parsed.hostname and not parsed.username and not parsed.password
        except ValueError:
            safe = False
        host = (parsed.hostname or "").lower() if safe else ""
        symbol = next((brand for brand in ("github", "linkedin") if host == brand + ".com" or host.endswith("." + brand + ".com")), "link")
        path = parsed.path.strip("/").split("/") if safe else []
        compact = ""
        if symbol == "github" and len(path) == 1 and path[0]:
            compact = path[0]
        elif symbol == "linkedin" and len(path) == 2 and path[0] in ("in", "company"):
            compact = path[1]
        contact_parts.append(link(value, href, symbol, compact) if safe else e(value))
    contacts = ''.join(f'<span class="contact-item">{part}</span>' for part in contact_parts)
    # PDF SVG rendering does not consistently inherit CSS currentColor.
    content = content.replace('stroke="currentColor"', f'stroke="{heading_color}"')
    contact_color = banner_text if design.template == 'creative' else heading_color
    contacts = contacts.replace('stroke="currentColor"', f'stroke="{contact_color}"')
    screen_body = font
    screen_size = {'small': '15px', 'medium': '16px', 'large': '18px'}[design.text_size]
    screen_gap = {'compact': '16px', 'comfortable': '24px', 'airy': '32px'}[design.spacing]
    headline = document.experience[0].title if document.experience else ''
    context = f'<p class="shared-context"><span>Shared for</span> {e(shared_for)}</p>' if shared_for else ''
    subtitle = f'<p class="professional-title">{e(headline)}</p>' if headline else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(contact.name or 'CV')}</title>
<style>
:root {{ --screen-body:{screen_body}; --heading-font:{heading}; --page-color:{page_color}; --photo-size:{photo_size}px; --photo-radius:{photo_radius}; --screen-size:{screen_size}; --screen-gap:{screen_gap}; --design-accent:{design.accent}; --readable-accent:{heading_color}; --on-accent:{banner_text}; --aside-line:{aside_line}; --modern-wash:{modern_wash}; --modern-line:{modern_line}; --theme-background:{background['images']}; --theme-background-size:{background['screen_size']}; --theme-background-position:{background['position']}; --theme-background-repeat:{background['repeat']}; --corner-top:{corner_top}; --corner-bottom:{corner_bottom}; }}
.identity {{ display:flex; align-items:flex-start; gap:22px; }}
.identity-copy {{ min-width:0; flex:1; }}
.role-heading {{ display:flex; gap:12px; align-items:flex-start; break-inside:avoid; }}
.role-body {{ min-width:0; flex:1; }}
.role-line {{ display:block; }}
.role-line h3 {{ margin:0; }}
.dates {{ margin:4px 0 0; font:600 10pt/1.35 Arial,"Liberation Sans",sans-serif; color:#53616d; font-variant-numeric:tabular-nums; }}
.company-badge {{ position:relative; display:inline-flex; align-items:center; justify-content:center; flex:0 0 34px; width:34px; height:34px; border:1px solid #d5dee6; border-radius:4px; background:#fff; color:#3d4b57; font:600 11px/1 Arial,sans-serif; letter-spacing:.02em; overflow:hidden; }}
.company-badge img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:contain; padding:3px; background:white; }}
.professional-title {{ display:none; }}
.contact-short {{ display:none; }}
.shared-context {{ display:none; }}
.design-icon {{ width:14px; height:14px; vertical-align:middle; margin-right:6px; flex-shrink:0; }}
.contact-item + .contact-item::before {{ content:' · '; }}
@page {{ size:A4; margin:15mm; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:white; color:#20252b; font-family:{font}; font-size:{size}pt; line-height:1.5; overflow-wrap:anywhere; }}
.resume {{ max-width:900px; margin:auto; padding:38px; }}
header {{ border-bottom:2px solid {design.accent}; padding-bottom:22px; margin-bottom:24px; }}
h1 {{ font-family:{heading}; font-size:32pt; line-height:1.12; margin:0 0 12px; letter-spacing:-.035em; }}
h2 {{ font-family:{heading}; color:{heading_color}; font-size:11pt; letter-spacing:.1em; text-transform:uppercase; margin:0 0 10px; border-bottom:1px solid #d9dfe2; padding-bottom:6px; break-after:avoid; }}
h3 {{ font-size:12pt; margin:0; break-after:avoid; }}
p {{ margin:4px 0 10px; }}
.contact {{ font:10pt/1.6 Arial,sans-serif; color:#47525c; }}
.section {{ margin-bottom:{space}px; }}
ul {{ padding-left:18px; margin:6px 0 12px; }} li {{ margin-bottom:5px; }}
.job-meta {{ font-size:10.5pt; color:{heading_color}; margin:3px 0 0; }}
.school-line {{ display:block; }}
.school-year {{ display:block; margin-top:3px; color:#53616d; font:600 10pt/1.4 Arial,"Liberation Sans",sans-serif; font-variant-numeric:tabular-nums; }}
.school p {{ margin:2px 0 0; color:#53616d; }}
.role {{ margin-bottom:{space}px; }} .school {{ margin-bottom:12px; }}
ul.skills {{ list-style:none; padding:0; }} ul.skills li {{ display:inline; }} ul.skills li:not(:last-child)::after {{ content:' · '; }}
.portrait {{ width:84px; height:84px; border-radius:50%; object-fit:cover; float:none; margin:0; flex:0 0 auto; }}
.columns {{ display:flex; gap:30px; align-items:flex-start; }} aside {{ width:27%; flex-shrink:0; }} main {{ min-width:0; flex:1; }}
.creative header {{ background:{creative_wash}; color:{banner_text}; padding:30px; border:0; }}
.creative .contact {{ color:{banner_text}; }}
a {{ color:inherit; text-decoration:underline; text-underline-offset:2px; }}
.creative h1 {{ font-size:36pt; }}
@media screen and (max-width:600px) {{ .resume {{ padding:22px; }} .columns {{ display:block; }} aside {{ width:100%; }} .identity {{ flex-direction:column; }} h1,.creative h1 {{ font-size:26pt; }} .creative header {{ padding:20px; }} .role-line {{ display:block; }} .dates {{ margin-top:3px; }} }}
{SCREEN_CSS}
{TEMPLATE_CSS}
@page cv {{ size:A4; margin:16mm; background-origin:border-box; background-clip:border-box; background-image:{background['images']}; background-position:{print_position}; background-size:{background['print_size']}; background-repeat:{background['repeat']}; }}
.portrait {{ width:var(--photo-size); height:var(--photo-size); border-radius:var(--photo-radius); }}
@media screen and (max-width:480px) {{ .portrait {{ width:min(var(--photo-size),120px); height:min(var(--photo-size),120px); }} }}
@media print {{ .portrait {{ width:{round(photo_size * .75)}px; height:{round(photo_size * .75)}px; }} }}
</style></head><body class="{design.template}-document"><article class="resume {design.template}"><header><div class="identity">{image}<div class="identity-copy">{context}<h1 data-edit-path="contact.name">{e(contact.name or 'CV')}</h1>{subtitle}<p class="contact">{contacts}</p></div></div></header>{content}</article></body></html>'''
