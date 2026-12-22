/** The page finder (Ctrl or Cmd + K). */
import {labels} from './state.js?v=0.10.0-5ea342dd';
import {$, esc, icon, nearest} from './ui.js?v=0.10.0-5ea342dd';

// Local navigation only. Avoid loading the workspace or indexing any private documents.
const finder = $('#page-search'),
  finderInput = $('#finder-query'),
  matches = $('#finder-results');

const navToggle = $('#nav-toggle');

const destinations = [
  ['analyst', 'Ask a question, simulate a review queue or score an order'],
  ['evaluations', 'Planner, retrieval and response times'],
  ['status', 'Uptime, release and service health'],
  [
    'demos',
    'Break the analyst, query the tables with SQL, inspect the evidence search, compare a model with and without evidence, ' +
      'browse planner errors, connect an AI client over MCP',
  ],
  ['explore', 'Preview records, categories and missing data'],
  ['models', 'Train a classifier, estimate duration and compare baselines'],
  ['forecast', 'Order volumes, weekly baseline and backtest'],
  ['segments', 'Clusters, anomalies and unusual records'],
  ['reviews', 'Ratings, sentiment and Portuguese excerpts'],
  ['knowledge', 'Search the document library for passages'],
  ['ask', 'Generate and download a workspace report'],
  ['studies', 'Experiments with reviews, retrieval and grounded generation'],
  ['project', 'Architecture, my contribution, code and tests'],
];

function findPages() {
  const terms = finderInput.value.trim().toLowerCase().split(/\s+/);
  const hits = destinations.filter(([id, description]) =>
    terms.every(term => `${id} ${labels[id]} ${description}`.toLowerCase().includes(term)),
  );
  matches.innerHTML =
    hits
      .map(
        ([id, description]) =>
          `<a href="#${id}"><span class="nav-icon">${icon(id)}</span><span><strong>${esc(labels[id])}</strong><small>${esc(
            description,
          )}</small></span></a>`,
      )
      .join('') || '<p>No matching pages. Try “model” or “review”.</p>';
  $('#finder-count').textContent = `${hits.length} pages found`;
}

function openFinder() {
  navToggle.setAttribute('aria-expanded', 'false');
  finderInput.value = '';
  findPages();
  finder.showModal();
  finderInput.focus();
  matches.scrollTop = 0;
}

export function setupFinder() {
  $('#open-finder').addEventListener('click', openFinder);
  if (!/Mac|iPhone|iPad/.test(navigator.platform)) $('#open-finder kbd').textContent = 'Ctrl K';
  $('#close-finder').addEventListener('click', () => finder.close());
  matches.addEventListener('click', event => {
    if (nearest(event, 'a')) finder.close();
  });
  finderInput.addEventListener('input', findPages);
  finder.addEventListener('keydown', event => {
    const links = [...matches.querySelectorAll('a')];
    if (event.key === 'Enter' && event.target === finderInput) links[0]?.click();
    if (!links.length || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    const next = links.indexOf(event.target) + (event.key === 'ArrowUp' ? -1 : 1);
    (links[next] || finderInput).focus();
  });
  document.addEventListener('keydown', event => {
    const command = (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k';
    if (!command || document.querySelector('dialog[open]')) return;
    event.preventDefault();
    openFinder();
  });
}
