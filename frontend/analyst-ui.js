/** Helpers for the analyst, evaluations and status pages. */
import {esc} from './ui.js?v=0.10.0-5ea342dd';

export const number = (value, digits = 2) => value.toLocaleString('en-US', {maximumFractionDigits: digits});

export const percent = value => (value == null ? '—' : `${number(100 * value, 1)}%`);

export const pretty = value => esc(typeof value === 'object' ? JSON.stringify(value, null, 2) : value);

export const saved = {capacity: 40, lists: ['promise', 'model'], question: '', answer: null};

export const publicData = `<p class="dp-source">Historical, delivered orders only ·
  <a href="https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce" target="_blank" rel="noopener noreferrer">Olist
    Brazilian E-Commerce</a>
  · <a href="./DATA_LICENSE.txt">CC BY-NC-SA 4.0 and data notes</a>. Independent educational project by Jashdeep Singh.</p>`;

const glyphs = {
  ask: '<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Z"/><path d="m7 13 3-3 3 2 4-5"/>',
  queue:
    '<path d="M4 6h7m4 0h5M4 12h2m4 0h10M4 18h10m4 0h2"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" ' +
    'r="2"/><circle cx="16" cy="18" r="2"/>',
  checks: '<path d="M4 20V4m0 16h16M9 15v-4m5 4V5m5 10V8"/>',
  send: '<path d="m21 3-7 18-4-8-8-4 19-6Zm0 0L10 13"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 1 1 8 0v3m-4 4v3"/>',
};

export const glyph = name => `<svg class="dp-icon" viewBox="0 0 24 24" aria-hidden="true">${glyphs[name]}</svg>`;

export function showConnection(indicator, text, replay = false) {
  indicator.className = 'connection' + (replay ? ' replay' : '');
  indicator.innerHTML = `<span class="status-dot"></span>${esc(text)}`;
}

export function heading(title, description, href, link) {
  return `<header class="dp-heading"><div>
    <div class="eyebrow">Olist · Evaluation report</div>
    <h1>${title}</h1><p>${description}</p>
    <div class="dp-heading-actions">
      <a class="dp-heading-link" href="${href}">${glyph('ask')}${link} <span aria-hidden="true">→</span></a>
    </div>
  </div></header>`;
}

export function benchmarkTable(title, description, headers, rows, footnote) {
  if (!rows.length) return '';
  return `<section class="dp-benchmark">
    <h3>${esc(title)}</h3><p>${esc(description)}</p>
    <table aria-label="${esc(title)}">
      <thead><tr>${headers.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead>
      <tbody>${rows
        .map(
          ([name, ...values]) => `<tr>
        <th scope="row">${esc(name || '—')}</th>
        ${values.map((value, i) => `<td><span aria-hidden="true">${esc(headers[i + 1])}</span>${esc(value)}</td>`).join('')}
      </tr>`,
        )
        .join('')}</tbody>
    </table>
    <p class="dp-caption">${esc(footnote)}</p>
  </section>`;
}

/** Copy a link, or show it in a field when the clipboard is blocked. */
export async function copyLink(button, link) {
  try {
    await navigator.clipboard.writeText(link);
    button.textContent = 'Link copied';
  } catch {
    button.replaceWith(
      Object.assign(document.createElement('input'), {
        value: link,
        readOnly: true,
        className: 'dp-share-field',
        ariaLabel: 'Share link',
      }),
    );
  }
}
