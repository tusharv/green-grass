<script>
  import { baseSections } from './editor.js';
  import { designPalettes, designTemplates, fontOptions } from './designDefaults.js';

  let { design = $bindable(), profile } = $props();

  const sectionChoices = $derived.by(() => {
    const custom = (profile?.custom_sections || []).map((section) => [section.id, section.title]);
    return [
      ...Object.entries(baseSections),
      ...custom,
    ];
  });

  function patch(change) {
    design = { ...design, ...change };
  }

  function toggleSection(id) {
    const sections = [...design.sections];
    const index = sections.indexOf(id);
    if (index >= 0) sections.splice(index, 1);
    else sections.push(id);
    patch({ sections });
  }
</script>

<div class="design-controls">
  <p class="lead">Pick a look below. Your link updates automatically and opens this design for anyone who has it.</p>
  <div class="template-list">
    {#each designTemplates as template (template.id)}
      <button
        type="button"
        class:selected={design.template === template.id}
        aria-pressed={design.template === template.id}
        onclick={() => patch({ template: template.id })}
      >
        <span class="mini-page {template.id}" aria-hidden="true"><i></i><b></b><em></em><em></em></span>
        <span class="template-meta"><strong>{template.name}</strong><small>{template.note}</small></span>
      </button>
    {/each}
  </div>
  <h3>Colour</h3>
  <div class="palette-list">
    {#each designPalettes as [key, name, colour] (key)}
      <button
        type="button"
        aria-label={name}
        title={name}
        aria-pressed={design.palette === key}
        class:chosen={design.palette === key}
        style:--swatch={colour}
        onclick={() => patch({ palette: key, accent: colour })}
      ></button>
    {/each}
  </div>
  <label>
    Custom accent
    <input type="color" value={design.accent} oninput={(event) => patch({ palette: 'custom', accent: event.currentTarget.value })} />
  </label>
  <label>
    Font pairing
    <select value={design.font} onchange={(event) => patch({ font: event.currentTarget.value })}>
      {#each fontOptions as [value, label] (value)}
        <option value={value}>{label}</option>
      {/each}
    </select>
  </label>
  <label>
    Text size
    <select value={design.text_size} onchange={(event) => patch({ text_size: event.currentTarget.value })}>
      <option value="small">Small</option>
      <option value="medium">Medium</option>
      <option value="large">Large</option>
    </select>
  </label>
  <label>
    Spacing
    <select value={design.spacing} onchange={(event) => patch({ spacing: event.currentTarget.value })}>
      <option value="compact">Compact</option>
      <option value="comfortable">Comfortable</option>
      <option value="airy">Airy</option>
    </select>
  </label>
  <label class="check">
    <input type="checkbox" checked={design.show_photo} onchange={(event) => patch({ show_photo: event.currentTarget.checked })} />
    Show profile photo
  </label>
  {#if design.show_photo}
    <label>
      Photo size
      <select value={design.photo_size} onchange={(event) => patch({ photo_size: event.currentTarget.value })}>
        <option value="small">Small</option>
        <option value="medium">Medium</option>
        <option value="large">Large</option>
      </select>
    </label>
    <label>
      Photo shape
      <select value={design.photo_shape} onchange={(event) => patch({ photo_shape: event.currentTarget.value })}>
        <option value="round">Round</option>
        <option value="square">Square</option>
        <option value="rounded">Rounded square</option>
        <option value="portrait">Arch</option>
      </select>
    </label>
  {/if}
  <fieldset class="sections">
    <legend>Sections to show</legend>
    {#each sectionChoices as [id, label] (id)}
      <label class="check">
        <input type="checkbox" checked={design.sections.includes(id)} onchange={() => toggleSection(id)} />
        {label}
      </label>
    {/each}
  </fieldset>
</div>

<style>
  .design-controls {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .lead {
    margin: 0;
    font-size: 12px;
    line-height: 1.55;
    color: var(--muted);
  }
  h3 {
    margin: 4px 0 0;
    font-size: 13px;
  }
  label {
    display: grid;
    gap: 5px;
    font-size: 12px;
    font-weight: 600;
  }
  select,
  input[type='color'] {
    width: 100%;
    min-width: 0;
    font-size: 13px;
    font-weight: 400;
  }
  input[type='color'] {
    height: 34px;
    padding: 3px;
  }
  .check {
    display: flex !important;
    align-items: flex-start;
    gap: 8px !important;
    font-weight: 400 !important;
    line-height: 1.5;
  }
  .check input {
    width: auto;
    margin-top: 3px;
  }
  .sections {
    border: 1px solid #dce5df;
    border-radius: 8px;
    padding: 10px 12px;
    margin: 0;
    display: grid;
    gap: 6px;
  }
  .sections legend {
    font-size: 12px;
    font-weight: 600;
    padding: 0 4px;
  }
  .template-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    align-items: start;
  }
  .template-list button {
    box-sizing: border-box;
    display: flex;
    align-items: center;
    justify-content: flex-start;
    gap: 9px;
    width: 100%;
    height: auto;
    min-height: 76px;
    max-height: none;
    padding: 10px;
    text-align: left;
    border: 1px solid var(--line);
    border-radius: 7px;
    background: white;
    color: var(--ink);
    font-weight: 400;
    font-size: 13px;
    line-height: 1.3;
    cursor: pointer;
    transform: none;
  }
  .template-list button:hover,
  .template-list button:active {
    background: #edf4ef;
    color: var(--ink);
    transform: none;
  }
  .template-list button.selected {
    border: 2px solid #245747;
    padding: 9px;
    background: #f4f9f5;
  }
  .template-meta {
    display: block;
    min-width: 0;
    flex: 1;
  }
  .template-meta strong {
    display: block;
    font-size: 13px;
    font-weight: 600;
    color: var(--ink);
  }
  .template-meta small {
    display: block;
    color: var(--muted);
    font-size: 10px;
    margin-top: 3px;
  }
  .mini-page {
    display: block;
    flex: 0 0 auto;
    flex-shrink: 0;
    width: 32px;
    height: 46px;
    border: 1px solid #d5dfd8;
    padding: 5px;
    margin: 0;
    background: #fff;
    box-sizing: border-box;
    font-style: normal;
  }
  .mini-page i,
  .mini-page b,
  .mini-page em {
    display: block;
    height: 2px;
    background: #91a99a;
    margin-bottom: 4px;
    font-style: normal;
  }
  .mini-page i {
    width: 70%;
    height: 4px;
    background: #245747;
  }
  .mini-page b {
    height: 1px;
    margin: 5px 0;
  }
  .mini-page.modern {
    border-right: 9px solid #dce9df;
  }
  .mini-page.creative {
    border-top: 10px solid #cddfd1;
  }
  .mini-page.minimal i {
    background: #526458;
  }
  .palette-list {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }
  .palette-list button {
    box-sizing: border-box;
    display: block;
    flex: 0 0 auto;
    width: 32px;
    height: 32px;
    min-width: 32px;
    min-height: 32px;
    max-width: 32px;
    max-height: 32px;
    padding: 0;
    border: 3px solid white;
    box-shadow: 0 0 0 1px #d6dfd9;
    border-radius: 50%;
    background: var(--swatch);
    color: transparent;
    font-size: 0;
    line-height: 0;
    cursor: pointer;
    transform: none;
  }
  .palette-list button:hover,
  .palette-list button:active {
    background: var(--swatch);
    filter: brightness(1.06);
    transform: none;
  }
  .palette-list button.chosen {
    box-shadow: 0 0 0 2px #245747;
  }
</style>