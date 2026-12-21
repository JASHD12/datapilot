/** Shared markup and formatting helpers. No page state. */
/**
 * @param {string} selector
 * @param {ParentNode} [scope]
 * @returns {any} The callers know which element their selector names.
 */
export const $ = (selector, scope = document) => scope.querySelector(selector);

/** @param {string} selector @param {ParentNode} [scope] @returns {any[]} */
export const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];

/**
 * The target of an event, or its nearest ancestor, that matches the selector.
 * @param {Event} event
 * @param {string} selector
 * @returns {any}
 */
export const nearest = (event, selector) => /** @type {Element} */ (event.target).closest(selector);

/** Wait until an element matches, for example after a page has loaded. Null after the timeout. */
export async function waitFor(selector, timeout = 8000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    const element = $(selector);
    if (element) return element;
    await new Promise(resolve => setTimeout(resolve, 80));
  }
  return null;
}

/** Escape a value for HTML text and quoted attributes. */
export const esc = value =>
  String(value ?? '').replace(
    /[&<>"']/g,
    char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[char],
  );

/** A readable number, or a dash when there is none. */
export const number = (value, digits = 0) =>
  Number.isFinite(Number(value)) && value !== null
    ? Number(value).toLocaleString('en-US', {maximumFractionDigits: digits})
    : '—';

export const percent = value =>
  Number.isFinite(Number(value)) && value !== null ? `${(Number(value) * 100).toFixed(1)}%` : '—';

const paths = {
  analyst: '<path d="M3 4h16v12h-8l-5 4v-4H3zM6 12l3-4 3 3 4-4"/>',
  evaluations: '<rect x="3" y="3" width="16" height="16" rx="3"/><path d="m6 11 3 3 7-7"/>',
  status: '<path d="M2 11h4l2-5 4 10 2-5h6"/>',
  demos: '<path d="M12 2 4 13h6l-1 7 9-11h-6z"/>',
  explore:
    '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="13" y="3" width="6" height="6" rx="1"/><rect x="3" y="13" ' +
    'width="6" height="6" rx="1"/><rect x="13" y="13" width="6" height="6" rx="1"/>',
  models:
    '<path d="m4 16 4-6 5 3 5-8"/><circle cx="4" cy="16" r="2"/><circle cx="8" cy="10" r="2"/><circle cx="13" cy="13" ' +
    'r="2"/><circle cx="18" cy="5" r="2"/>',
  forecast: '<path d="M3 3v16h16M5 14l4-5 4 3 6-7"/><path d="M15 5h4v4"/>',
  segments:
    '<circle cx="7" cy="7" r="3"/><circle cx="16" cy="8" r="2"/><circle cx="10" cy="16" r="4"/><circle cx="18" cy="17" r="1"/>',
  reviews: '<path d="M3 4h16v12H9l-5 4v-4H3zM7 8h8M7 12h5"/>',
  knowledge: '<path d="M5 3h9l4 4v13H5zM14 3v5h4M8 12h7M8 16h5"/>',
  ask: '<path d="M3 4h16v12H9l-5 4v-4H3zM7 8h8M7 12h5"/>',
  studies: '<path d="M4 3h14v17H4zM7 7h8M7 11h4M7 15l2 2 5-5"/>',
  project: '<path d="M4 18 18 4M7 4h11v11M4 5v13h13"/>',
  workbench: '<path d="M3 7h16v11H3zM8 7V4h6v3M3 12h16"/>',
  upload: '<path d="M11 15V3m-4 4 4-4 4 4M3 14v5h16v-5"/>',
  shield: '<path d="m11 2 8 3v6c0 5-8 9-8 9S3 16 3 11V5zM7 10l3 3 5-6"/>',
  database: '<ellipse cx="11" cy="5" rx="8" ry="3"/><path d="M3 5v12c0 4 16 4 16 0V5M3 11c0 4 16 4 16 0"/>',
};

export const icon = name => `<svg viewBox="0 0 22 22" aria-hidden="true">${paths[name] || paths.explore}</svg>`;

let toastTimer;
export function toast(message, error = false) {
  const element = $('#toast');
  element.textContent = message;
  element.hidden = false;
  element.className = `toast${error ? ' error' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (element.hidden = true), 6000);
}

export function button(action, title, primary = false, extra = '') {
  return `<button type="button" class="button${primary ? ' primary' : ''}" data-action="${action}" ${extra}>${esc(title)}</button>`;
}

export function heading(eyebrow, title, description, actions = '') {
  return `<div class="page-heading"><div><div class="eyebrow">${esc(eyebrow)}</div><h1>${esc(title)}</h1><p>${esc(description)}</p></div>${
    actions ? `<div class="page-actions">${actions}</div>` : ''
  }</div>`;
}

export function note(text) {
  return `<div class="provenance">${icon('shield')}<p>${esc(text)}</p></div>`;
}

export function limits(items) {
  return (items || []).length
    ? `<details class="json-details"><summary>Assumptions and limitations (${items.length})</summary><ul>${items
        .map(item => `<li>${esc(item)}</li>`)
        .join('')}</ul></details>`
    : '';
}

export function details(title, value) {
  return `<details class="json-details"><summary>${esc(title)}</summary><pre>${esc(JSON.stringify(value, null, 2))}</pre></details>`;
}

export function empty(title, text) {
  return `<div class="empty-state"><span class="empty-icon">${icon('explore')}</span><strong>${esc(title)}</strong>${esc(text)}</div>`;
}

export function metric(label, value, caption, glyph = 'explore') {
  return `<div class="metric"><div class="metric-top"><span>${esc(label)}</span><span
    class="metric-icon">${icon(glyph)}</span></div><div class="metric-value${
      String(value).length > 8 ? ' metric-text' : ''
    }">${esc(value)}</div><div class="metric-bottom">${esc(caption)}</div></div>`;
}

export function table(rows, columns = null, max = 15) {
  if (!rows?.length) return empty('No rows available', 'Load a dataset or run the relevant experiment.');
  const keys = columns || Object.keys(rows[0]);
  const cell = value =>
    esc(
      typeof value === 'number'
        ? number(value, 3)
        : value !== null && typeof value === 'object'
          ? JSON.stringify(value)
          : (value ?? '—'),
    );
  const preview = rows.slice(0, max);
  const numeric = new Set(
    keys.filter(key => {
      const values = preview.map(row => row[key]).filter(value => value != null && value !== '—');
      return values.length && values.every(value => typeof value === 'number' || /^-?\d[\d,]*(\.\d+)?%?$/.test(value));
    }),
  );
  const heading = key =>
    `<th scope="col" class="${numeric.has(key) ? 'numeric' : ''}">${esc(key.replaceAll('_', ' '))}</th>`;
  const data = (key, value) => {
    const className = numeric.has(key)
      ? 'numeric'
      : typeof value === 'object' || String(value).length > 36
        ? 'text-wrap'
        : '';
    return `<td class="${className}">${cell(value)}</td>`;
  };
  return `<div class="table-wrap" tabindex="0" role="group" aria-label="Table of ${esc(
    keys.slice(0, 4).join(', ').replaceAll('_', ' '),
  )}"><table class="data-table">
    <thead><tr>${keys.map(heading).join('')}</tr></thead>
    <tbody>${preview.map(row => `<tr>${keys.map(key => data(key, row[key])).join('')}</tr>`).join('')}</tbody>
  </table></div>`;
}

export function panel(title, subtitle, content, tag = '', footer = '') {
  return `<section class="panel"><div class="panel-head"><div><h2>${esc(title)}</h2>${
    subtitle ? `<p class="panel-subtitle">${esc(subtitle)}</p>` : ''
  }</div>${tag ? `<span class="panel-tag">${esc(tag)}</span>` : ''}</div><div class="panel-body">${content}</div>${
    footer ? `<div class="panel-foot">${esc(footer)}</div>` : ''
  }</section>`;
}

export function studyDoc(path, title) {
  return `<a class="button" href="https://github.com/JASHD12/datapilot/blob/main/${path}" target="_blank"
    rel="noopener noreferrer">${esc(title)} <span aria-hidden="true">↗</span></a>`;
}

export function revealResult(id) {
  const element = document.getElementById(id);
  if (!element) return;
  element.focus({preventScroll: true});
  element.scrollIntoView({behavior: 'auto', block: 'start'});
}

/** Offer a blob as a file. */
export function download(blob, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
