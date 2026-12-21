/** The page state, the active workspace and small views of it. */
import {esc, icon, number} from './ui.js?v=0.10.0-5c61732c';

// app.js sets this. Modules call render() after they change the state.
const page = {draw: () => {}};
export const onRender = draw => {
  page.draw = draw;
};
export const render = () => page.draw();
/** Where a page draws itself: below the first screen, inside <main>.
 * @type {HTMLElement} */
export const main = document.querySelector('#page');

/**
 * Pages add their own fields, for example the choices of the research studies.
 * @type {{route: string, workspace: any, config: import('./types.d.ts').SiteConfig, [field: string]: any}}
 */
export const state = {
  workspace: null,
  replay: false,
  config: {},
  route: 'analyst',
  answer: null,
  search: [],
  busy: false,
  prediction: null,
  reviewSearch: '',
  sampleResults: {},
  sampleErrors: {},
  samplePending: null,
  studies: {status: 'idle', review: null, retrieval: null, generation: null, errors: {}},
  studyTab: 'review',
  studyCohort: 'test',
  studyQuestionSplit: 'test',
  studyQuestionLanguage: 'all',
  studyQuestionKind: 'all',
  studyCaseId: '',
  studyRetrievalMethod: 'lexical',
  studyGenerationSplit: 'test',
  studyGenerationCaseId: '',
  studyGenerationMethod: 'grounded_validated',
  semantic: {status: 'idle', progress: '', error: null, query: '', mode: 'dense', result: null, pending: false},
  generation: {
    status: 'idle',
    progress: '',
    error: null,
    query: 'Why can accuracy be misleading for late delivery?',
    result: null,
    retrieval: null,
    pending: false,
  },
};

export const labels = {
  analyst: 'Delivery analyst',
  evaluations: 'Analyst evaluations',
  status: 'Service status',
  demos: 'Live demos',
  project: 'About DataPilot',
  explore: 'Data exploration',
  models: 'Model evaluation',
  forecast: 'Time-series forecasting',
  segments: 'Segments & unusual profiles',
  reviews: 'Customer review analysis',
  knowledge: 'Document library',
  ask: 'Evidence reports',
  studies: 'Research studies',
};

export function source() {
  return state.workspace?.source || {kind: 'unknown', label: 'Source not specified'};
}

export function results() {
  return state.workspace?.results || {};
}

export function profile() {
  return state.workspace?.profile || {};
}

export function strip() {
  return `<p class="dataset-line">${icon('database')}<span>${esc(source().label)} · ${number(profile().rows)} rows · ${number(
    profile().column_count ?? profile().columns,
  )} columns</span></p>`;
}

export function repoButton(className = 'button') {
  const url = /^https:\/\/github\.com\//.test(state.config.github_url)
    ? state.config.github_url
    : 'https://github.com/JASHD12/datapilot';
  return `<a class="${className}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">View on GitHub <span
    aria-hidden="true">↗</span></a>`;
}

export const datasetUrl = 'https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce';

export function attribution() {
  if (source().kind !== 'public') return '';
  return `<div class="source-attribution"><strong>Public data, visible provenance.</strong> Olist Brazilian e-commerce ·
    historical 2016–2018 records · <a href="${datasetUrl}" target="_blank" rel="noopener noreferrer">Dataset and attribution
  ↗</a> · CC BY-NC-SA 4.0. This is an independent portfolio demonstration, not an Olist service.</div>`;
}
