/** Page settings in the address, and the links under a page heading. */
import {main, render, state} from './state.js?v=0.10.0-5c61732c';
import {$, esc, toast} from './ui.js?v=0.10.0-5c61732c';

export function viewChoice(key, choices) {
  const value = new URLSearchParams(location.hash.split('?')[1]).get(key);
  return choices.includes(value) ? value : choices[0];
}

export function options(key, title, entries) {
  const active = viewChoice(
    key,
    entries.map(([value]) => value),
  );
  return `<div class="view-options" role="group" aria-label="${esc(title)}">${entries
    .map(
      ([value, text]) =>
        `<button type="button" data-choice="${esc(key)}" data-value="${esc(value)}"
          aria-pressed="${value === active}">${esc(text)}</button>`,
    )
    .join('')}</div>`;
}

// Serialize only choices from the published experiments, never questions or file contents.
/** @type {Record<string, [string, string[]]>} */
const studyFilters = {
  studyTab: ['study', ['review', 'retrieval', 'generation']],
  studyCohort: ['cohort', ['test', 'novel_text_test']],
  studyQuestionSplit: ['split', ['test', 'dev']],
  studyQuestionLanguage: ['lang', ['all', 'en', 'pt']],
  studyQuestionKind: ['kind', ['all', 'answerable', 'unanswerable']],
  studyRetrievalMethod: ['method', ['lexical', 'dense', 'hybrid']],
  studyGenerationMethod: ['model', ['grounded_validated', 'plain', 'grounded']],
  studyGenerationSplit: ['set', ['test', 'dev']],
};

export function readStudyFilters() {
  for (const [field, [key, choices]] of Object.entries(studyFilters)) state[field] = viewChoice(key, choices);
  for (const [kind, field] of [
    ['retrieval', 'studyCaseId'],
    ['generation', 'studyGenerationCaseId'],
  ]) {
    state[field] = viewChoice(kind, ['', ...(state.studies[kind]?.cases || []).map(item => item.id)]);
  }
}

function viewHash(key, value) {
  const params = new URLSearchParams();
  if (state.route === 'studies') {
    for (const [field, [name, choices]] of Object.entries(studyFilters)) {
      if (state[field] !== choices[0]) params.set(name, state[field]);
    }
    if (state.studyCaseId) params.set('retrieval', state.studyCaseId);
    if (state.studyGenerationCaseId) params.set('generation', state.studyGenerationCaseId);
  } else if (key) params.set(key, value);
  const suffix = params.toString();
  return `#${state.route}${suffix ? '?' + suffix : ''}`;
}

export function setView(key, value) {
  history.replaceState(null, '', viewHash(key, value));
  render();
}

export function addShortcuts() {
  const targets = {
    explore: [
      ['Activity', '.grid-two'],
      ['Sample records', '.section-heading'],
      ['Column quality', '#field-quality'],
    ],
    models: [
      ['Experiments', '.model-intro'],
      ['Score an order', '.inference-panel'],
      ['Classification', '#recorded-classification'],
      ['Regression', '#recorded-regression'],
    ],
    forecast: [
      ['Projection', '#recorded-forecast'],
      ['Backtest', '.grid-equal'],
    ],
    segments: [
      ['Clusters', '#cluster-summary'],
      ['Unusual profiles', '.grid-equal + .panel'],
    ],
    reviews: [
      ['Models', '.grid-equal'],
      ['Errors', '.confusion-table'],
      ['Find excerpts', '.knowledge-search'],
    ],
    knowledge: [
      ['Find passages', '.knowledge-search'],
      ['Sources', '.document-list'],
    ],
    ask: [
      ['Question', '.ask-form'],
      ['Report', '.answer'],
      ['Method', '.ask-layout aside'],
    ],
    studies: [
      ['Study', '.study-tabs'],
      ['Metrics', '.study-controls'],
      ['Examples', '.study-question-field'],
      ['Download', '.study-content .study-actions'],
    ],
    project: [
      ['Architecture', '#architecture'],
      ['My contribution', '#contribution'],
      ['Contact', '.case-footer'],
    ],
  };
  const shortcuts = document.createElement('nav');
  shortcuts.className = 'view-links';
  shortcuts.setAttribute('aria-label', 'On this page');
  for (const [name, selector] of targets[state.route] || []) {
    const section = $(selector, main);
    if (!section) continue;
    const jump = document.createElement('button');
    jump.type = 'button';
    jump.textContent = name;
    jump.addEventListener('click', () => {
      if (!section.hasAttribute('tabindex')) section.tabIndex = -1;
      section.focus({preventScroll: true});
      section.scrollIntoView({block: 'start'});
    });
    shortcuts.append(jump);
  }
  if (['studies', 'explore', 'forecast', 'segments', 'project'].includes(state.route)) {
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'view-copy';
    copy.textContent = 'Copy view link';
    copy.addEventListener('click', async () => {
      try {
        const selected = $('[data-choice][aria-pressed=true]', main)?.dataset;
        const hash = viewHash(selected?.choice, selected?.value);
        await navigator.clipboard.writeText(`${location.origin}${location.pathname}${hash}`);
        toast('View link copied. Only page settings are shared.');
      } catch {
        toast('Copy the link in your address bar to share this view.');
      }
    });
    shortcuts.append(copy);
  }
  if (shortcuts.children.length > 1) $('.page-heading', main)?.after(shortcuts);
}
