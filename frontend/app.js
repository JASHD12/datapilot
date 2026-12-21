import {mountAnalyst, parseShare} from './analyst.js?v=0.7.0-e2c1e1e5';
import {linearPredict} from './review-queue.js?v=0.7.0-e2c1e1e5';

(() => {
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const main = $('#main');
  const state = {
    workspace: null,
    replay: false,
    config: {},
    route: 'analyst',
    answer: null,
    search: [],
    busy: false,
    prediction: null,
    reviewSearch: '',
    apiWorkspace: null,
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
  let sampleRequestId = 0;
  let sampleWorker = null;
  let samplePayload = null;
  let semanticClient = null;
  let semanticRequestId = 0;
  let generationClient = null;
  let generationRequestId = 0;
  const esc = value =>
    String(value ?? '').replace(
      /[&<>"']/g,
      char => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[char],
    );
  const number = (value, digits = 0) =>
    Number.isFinite(Number(value)) && value !== null
      ? Number(value).toLocaleString('en-US', {maximumFractionDigits: digits})
      : '—';
  const percent = value =>
    Number.isFinite(Number(value)) && value !== null ? `${(Number(value) * 100).toFixed(1)}%` : '—';
  const labels = {
    analyst: 'Delivery analyst',
    evaluations: 'Analyst evaluations',
    status: 'Service status',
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
  const paths = {
    analyst: '<path d="M3 4h16v12h-8l-5 4v-4H3zM6 12l3-4 3 3 4-4"/>',
    evaluations: '<rect x="3" y="3" width="16" height="16" rx="3"/><path d="m6 11 3 3 7-7"/>',
    status: '<path d="M2 11h4l2-5 4 10 2-5h6"/>',
    explore:
      '<rect x="3" y="3" width="6" height="6" rx="1"/><rect x="13" y="3" width="6" height="6" rx="1"/><rect x="3" y="13" width="6" height="6" rx="1"/><rect x="13" y="13" width="6" height="6" rx="1"/>',
    models:
      '<path d="m4 16 4-6 5 3 5-8"/><circle cx="4" cy="16" r="2"/><circle cx="8" cy="10" r="2"/><circle cx="13" cy="13" r="2"/><circle cx="18" cy="5" r="2"/>',
    forecast: '<path d="M3 3v16h16M5 14l4-5 4 3 6-7"/><path d="M15 5h4v4"/>',
    segments:
      '<circle cx="7" cy="7" r="3"/><circle cx="16" cy="8" r="2"/><circle cx="10" cy="16" r="4"/><circle cx="18" cy="17" r="1"/>',
    reviews: '<path d="M3 4h16v12H9l-5 4v-4H3zM7 8h8M7 12h5"/>',
    knowledge: '<path d="M5 3h9l4 4v13H5zM14 3v5h4M8 12h7M8 16h5"/>',
    ask: '<path d="M3 4h16v12H9l-5 4v-4H3zM7 8h8M7 12h5"/>',
    studies: '<path d="M4 3h14v17H4zM7 7h8M7 11h4M7 15l2 2 5-5"/>',
    project: '<path d="M4 18 18 4M7 4h11v11M4 5v13h13"/>',
    upload: '<path d="M11 15V3m-4 4 4-4 4 4M3 14v5h16v-5"/>',
    shield: '<path d="m11 2 8 3v6c0 5-8 9-8 9S3 16 3 11V5zM7 10l3 3 5-6"/>',
    database: '<ellipse cx="11" cy="5" rx="8" ry="3"/><path d="M3 5v12c0 4 16 4 16 0V5M3 11c0 4 16 4 16 0"/>',
  };
  const icon = name => `<svg viewBox="0 0 22 22" aria-hidden="true">${paths[name] || paths.explore}</svg>`;
  document.querySelectorAll('[data-icon]').forEach(element => (element.innerHTML = icon(element.dataset.icon)));

  // The compact menu survives route changes and workbench renders.
  const navToggle = $('#nav-toggle');
  const navigation = $('#navigation');
  navigation?.querySelectorAll('[data-route]').forEach(link => {
    link.title = labels[link.dataset.route] || link.textContent.trim();
  });
  if (navToggle && navigation) {
    const mobile = matchMedia('(max-width: 760px)');
    const expanded = () => navToggle.getAttribute('aria-expanded') === 'true';
    const close = () => navToggle.setAttribute('aria-expanded', 'false');
    navToggle.addEventListener('click', () => {
      navToggle.setAttribute('aria-expanded', String(!expanded()));
      // Move keyboard focus into the menu, which precedes its toggle in the DOM.
      if (expanded()) ($('#workbench-links a.active') || $('#workbench-links a'))?.focus({preventScroll: true});
    });
    document.addEventListener('click', event => {
      if (!expanded() || navToggle.contains(event.target)) return;
      if (!navigation.contains(event.target) || event.target.closest('a')) close();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && expanded()) {
        close();
        navToggle.focus();
      }
    });
    mobile.addEventListener('change', event => {
      if (!event.matches) close();
    });
    window.addEventListener('hashchange', close);
  }

  // Keep the user's choice on this device. The default continues following the OS.
  const preference = $('#theme'),
    systemDark = matchMedia('(prefers-color-scheme: dark)');
  function applyTheme() {
    const dark = preference.value === 'dark' || (preference.value === 'system' && systemDark.matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    $('meta[name=theme-color]').content = dark ? '#142138' : '#305ce8';
  }
  try {
    const saved = localStorage.getItem('datapilot-theme');
    if (['light', 'dark'].includes(saved)) preference.value = saved;
  } catch {
    /* The preference still works when storage is disabled. */
  }
  applyTheme();
  preference.addEventListener('change', () => {
    applyTheme();
    try {
      localStorage.setItem('datapilot-theme', preference.value);
    } catch {
      /* Session only. */
    }
  });
  systemDark.addEventListener('change', applyTheme);

  // Local navigation only. Avoid loading the workspace or indexing any private documents.
  const finder = $('#page-search'),
    finderInput = $('#finder-query'),
    matches = $('#finder-results');
  const destinations = [
    ['analyst', 'Ask a question, simulate a review queue or score an order'],
    ['evaluations', 'Planner, retrieval and response times'],
    ['status', 'Uptime, release and service health'],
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
            `<a href="#${id}"><span class="nav-icon">${icon(id)}</span><span><strong>${esc(labels[id])}</strong><small>${esc(description)}</small></span></a>`,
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
  $('#open-finder').addEventListener('click', openFinder);
  if (!/Mac|iPhone|iPad/.test(navigator.platform)) $('#open-finder kbd').textContent = 'Ctrl K';
  $('#close-finder').addEventListener('click', () => finder.close());
  matches.addEventListener('click', event => {
    if (event.target.closest('a')) finder.close();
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
    if (
      (event.metaKey || event.ctrlKey) &&
      event.key.toLowerCase() === 'k' &&
      !document.querySelector('dialog[open]')
    ) {
      event.preventDefault();
      openFinder();
    }
  });
  $('.skip-link').addEventListener('click', event => {
    event.preventDefault();
    main.focus();
  });

  function toast(message, error = false) {
    const element = $('#toast');
    element.textContent = message;
    element.hidden = false;
    element.className = `toast${error ? ' error' : ''}`;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => (element.hidden = true), 6000);
  }
  function source() {
    return state.workspace?.source || {kind: 'unknown', label: 'Source not specified'};
  }
  function results() {
    return state.workspace?.results || {};
  }
  function profile() {
    return state.workspace?.profile || {};
  }
  function sourceKind() {
    return source().kind === 'synthetic'
      ? 'SYNTHETIC DEMONSTRATION'
      : source().kind === 'public'
        ? 'PUBLIC HISTORICAL DATA'
        : 'LOCAL DATASET';
  }
  function button(action, title, primary = false, extra = '') {
    return `<button type="button" class="button${primary ? ' primary' : ''}" data-action="${action}" ${extra}>${esc(title)}</button>`;
  }
  function heading(eyebrow, title, description, actions = '') {
    return `<div class="page-heading"><div><div class="eyebrow">${esc(eyebrow)}</div><h1>${esc(title)}</h1><p>${esc(description)}</p></div>${actions ? `<div class="page-actions">${actions}</div>` : ''}</div>`;
  }
  function strip() {
    return `<p class="dataset-line">${icon('database')}<span>${esc(source().label)} · ${number(profile().rows)} rows · ${number(profile().column_count ?? profile().columns)} columns</span></p>`;
  }
  function viewChoice(key, choices) {
    const value = new URLSearchParams(location.hash.split('?')[1]).get(key);
    return choices.includes(value) ? value : choices[0];
  }
  function options(key, title, entries) {
    const active = viewChoice(
      key,
      entries.map(([value]) => value),
    );
    return `<div class="view-options" role="group" aria-label="${esc(title)}">${entries
      .map(
        ([value, text]) =>
          `<button type="button" data-choice="${esc(key)}" data-value="${esc(value)}" aria-pressed="${value === active}">${esc(text)}</button>`,
      )
      .join('')}</div>`;
  }
  // Serialize only choices from the published experiments, never questions or file contents.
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
  function readStudyFilters() {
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
  function setView(key, value) {
    history.replaceState(null, '', viewHash(key, value));
    render();
  }
  function addShortcuts() {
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
  function note(text) {
    return `<div class="provenance">${icon('shield')}<p>${esc(text)}</p></div>`;
  }
  function limits(items) {
    return (items || []).length
      ? `<details class="json-details"><summary>Assumptions and limitations (${items.length})</summary><ul>${items.map(item => `<li>${esc(item)}</li>`).join('')}</ul></details>`
      : '';
  }
  function details(title, value) {
    return `<details class="json-details"><summary>${esc(title)}</summary><pre>${esc(JSON.stringify(value, null, 2))}</pre></details>`;
  }
  function empty(title, text) {
    return `<div class="empty-state"><span class="empty-icon">${icon('explore')}</span><strong>${esc(title)}</strong>${esc(text)}</div>`;
  }
  function metric(label, value, caption, glyph = 'explore') {
    return `<div class="metric"><div class="metric-top"><span>${esc(label)}</span><span class="metric-icon">${icon(glyph)}</span></div><div class="metric-value${String(value).length > 8 ? ' metric-text' : ''}">${esc(value)}</div><div class="metric-bottom">${esc(caption)}</div></div>`;
  }
  function table(rows, columns = null, max = 15) {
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
        return (
          values.length && values.every(value => typeof value === 'number' || /^-?\d[\d,]*(\.\d+)?%?$/.test(value))
        );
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
    return `<div class="table-wrap" tabindex="0" role="group" aria-label="Table of ${esc(keys.slice(0, 4).join(', ').replaceAll('_', ' '))}"><table class="data-table">
      <thead><tr>${keys.map(heading).join('')}</tr></thead>
      <tbody>${preview.map(row => `<tr>${keys.map(key => data(key, row[key])).join('')}</tr>`).join('')}</tbody>
    </table></div>`;
  }
  function panel(title, subtitle, content, tag = '', footer = '') {
    return `<section class="panel"><div class="panel-head"><div><h2>${esc(title)}</h2>${subtitle ? `<p class="panel-subtitle">${esc(subtitle)}</p>` : ''}</div>${tag ? `<span class="panel-tag">${esc(tag)}</span>` : ''}</div><div class="panel-body">${content}</div>${footer ? `<div class="panel-foot">${esc(footer)}</div>` : ''}</section>`;
  }
  function chartTable(rows, title, sourceLabel) {
    return `<details class="chart-values"><summary>View data table · ${number(rows.length)} rows</summary>
      <p>${esc(title)} · ${esc(sourceLabel)}</p>${table(rows, null, rows.length)}</details>`;
  }
  function bars(rows, label = 'category', value = 'count', unit = 'orders') {
    if (!rows?.length) return empty('No distribution available', 'This dataset does not contain the selected fields.');
    const shown = rows.slice(0, 8);
    const max = Math.max(Number.EPSILON, ...shown.map(row => Number(row[value]) || 0));
    const display = row => String(row[label]).replaceAll('_', ' ');
    const sourceLabel = state.route === 'reviews' ? 'Review experiment' : source().label;
    const units =
      value === 'importance'
        ? 'relative importance'
        : source().kind !== 'public' && unit === 'orders'
          ? 'records'
          : unit;
    return `<div class="bars">${shown.map(row => `<div class="bar-row"><div class="bar-row-head"><span>${esc(display(row))}</span><strong>${number(row[value], value === 'importance' ? 3 : 0)}</strong></div><div class="bar-track"><div class="bar-fill" style="width:${Math.max(0, (Number(row[value]) / max) * 100)}%"></div></div></div>`).join('')}</div>
      <p class="chart-source">${esc(units)} · ${esc(sourceLabel)}</p>
      ${chartTable(
        shown.map(row => ({[label]: display(row), [units]: row[value]})),
        units,
        sourceLabel,
      )}`;
  }
  // Keep the text in HTML so resizing the plot never shrinks the labels.
  let chartId = 0;
  function lineChart(rows, series = [{key: 'count', label: 'Observed', color: 'var(--blue)'}], height = 228) {
    if (!rows?.length)
      return empty('No time series available', 'Provide a complete date column to explore changes over time.');
    const present = value => value != null && Number.isFinite(Number(value));
    const points = rows.filter(row => series.some(line => present(row[line.key])));
    if (!points.length) return empty('No numeric values', 'The series does not have numeric chart values.');
    const values = points
      .flatMap(row => series.map(line => row[line.key]))
      .filter(present)
      .map(Number);
    const min = Math.min(0, ...values),
      max = Math.max(1, ...values);
    const range = max - min;
    const x = index => (points.length === 1 ? 50 : (100 * index) / (points.length - 1)).toFixed(3);
    const y = value => (100 - ((value - min) * 100) / range).toFixed(3);
    const grid = Array.from({length: 5}, (_, i) => {
      const value = min + (range * i) / 4;
      return `<div class="grid-line" style="top:${y(value)}%"><span>${number(value, range < 10 ? 2 : 0)}</span></div>`;
    }).join('');
    const fillId = `area-${++chartId}`;
    const lines = series
      .map(line => {
        let active = false;
        const d = points
          .map((row, i) => {
            if (!present(row[line.key])) {
              active = false;
              return '';
            }
            const command = active ? 'L' : 'M';
            active = true;
            return `${command}${x(i)},${y(row[line.key])}`;
          })
          .join(' ');
        const area =
          series.length === 1 && points.length > 1 ? `<path d="${d} L100,100 H0 Z" fill="url(#${fillId})"/>` : '';
        return `${area}<path d="${d}" fill="none" stroke="${line.color}" stroke-width="${line.width || 2.4}" vector-effect="non-scaling-stroke" ${line.dashed ? 'stroke-dasharray="6 5"' : ''} stroke-linejoin="round" stroke-linecap="round"/>`;
      })
      .join('');
    const ticks = [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])];
    const date = i => String(points[i].date ?? i).slice(0, 10);
    const units = source().kind === 'public' ? 'Orders per day' : 'Records per day';
    const sourceLabel =
      state.route === 'forecast' ? results().forecast.data_provenance?.label || source().label : source().label;
    const description = `${units} · ${series.map(line => line.label).join(', ')} from ${date(0)} to ${date(points.length - 1)}`;
    return `<div class="chart-container">
      <div class="chart-plot" role="img" aria-label="${esc(description)}" style="height:${height}px">
        ${grid}<svg class="chart-svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="${fillId}" x2="0" y2="1"><stop stop-color="var(--blue)" stop-opacity=".19"/><stop offset="1" stop-color="var(--blue)" stop-opacity=".01"/></linearGradient></defs>
          ${lines}
        </svg>
        <div class="chart-dates">${ticks.map(i => `<span>${esc(date(i))}</span>`).join('')}</div>
      </div>
      <div class="chart-caption">${series.map(line => `<span class="legend-item"><span class="legend-line${line.dashed ? ' dashed' : ''}" style="color:${line.color}"></span>${esc(line.label)}</span>`).join('')}</div>
      <p class="chart-source">${esc(units)} · ${esc(sourceLabel)}</p>
      ${chartTable(
        points.map((row, i) =>
          Object.fromEntries([['date', date(i)], ...series.map(line => [line.label, row[line.key]])]),
        ),
        units,
        sourceLabel,
      )}
    </div>`;
  }
  function modelTable(result) {
    const models = result?.models || [];
    if (!models.length)
      return empty(
        'No experiment recorded yet',
        state.replay
          ? 'This saved demonstration does not include this experiment.'
          : 'Run an experiment to compare fixed models against a simple baseline.',
      );
    const metrics = [...new Set(models.flatMap(model => Object.keys(model.metrics || {})))];
    return table(
      models.map(model =>
        Object.fromEntries([
          ['model', model.name],
          ...metrics.map(key => [key, model.metrics[key] == null ? '—' : number(model.metrics[key], 4)]),
        ]),
      ),
      ['model', ...metrics],
    );
  }
  function taskResult(result) {
    if (!result) return '';
    const split = result.split || {};
    return `<div class="result-block" id="recorded-${esc(result.task)}" tabindex="-1">${panel(`${result.task === 'classification' ? 'Classification' : 'Regression'} comparison`, `Target: ${result.target} · ${split.method || 'Recorded split'}`, modelTable(result), 'FULL-DATA RECORDED METRICS')}
    <div class="grid-equal space-top">${panel('Inputs and validation', 'Inspect what the models were allowed to see.', `<dl class="stat-list"><div><dt>Training rows</dt><dd>${number(result.train_rows)}</dd></div><div><dt>Holdout rows</dt><dd>${number(result.test_rows)}</dd></div></dl><div class="stack-list">${(result.features || []).map(feature => `<span class="stack-chip">${esc(feature)}</span>`).join('')}</div>${details('Split and feature exclusions', {split, excluded_features: result.excluded_features, selection_method: result.selection_method})}${details('Model definitions', result.model_definitions || [])}`, 'TIME BOUNDARY')}${panel('Feature importance', 'Feature importance measures association. It cannot establish causation.', bars(result.feature_importance || [], 'feature', 'importance'), 'PREDECLARED MODEL')}</div>${limits(result.limitations)}${details('Run provenance', result.provenance || {data_provenance: result.data_provenance})}${details('Holdout examples', result.predictions || [])}</div>`;
  }

  function explore() {
    const p = profile(),
      charts = p.charts || {},
      columns = p.column_details || (Array.isArray(p.columns) ? p.columns : []);
    const activity = charts.daily_orders || [];
    const count = viewChoice('window', ['90', '30', '365']);
    const visible = activity.slice(-Number(count));
    const peak = visible.reduce((best, row) => (!best || row.count > best.count ? row : best), null);
    const unit = source().kind === 'public' ? 'orders' : 'rows';
    const windows = options('window', 'Activity window', [
      ['90', '90 days'],
      ['30', '30 days'],
      ['365', '365 days'],
    ]);
    return (
      heading(
        '01 / Data exploration',
        'Dataset overview',
        'Check daily activity, missing values and sample records before running a model.',
        state.replay
          ? source().kind === 'public'
            ? '<a href="#models" class="button primary">Compare models →</a>'
            : button('load-olist', 'Open Olist example', true)
          : `${button('load-olist', 'Open Olist example')}${button('reset-demo', 'Load synthetic demo')}${button('upload-dataset', 'Upload CSV', true)}`,
      ) +
      strip() +
      `<div class="metrics">${metric('Dataset rows', number(p.rows), 'Records in the active workspace', 'database')}${metric('Columns', number(typeof p.columns === 'number' ? p.columns : p.column_count), `${number(p.numerical?.length)} numeric / ${number(p.categorical?.length)} categorical`)}${metric('Missing cells', number(p.missing_cells), 'Missing values retained for inspection', 'shield')}${metric('Duplicate rows', number(p.duplicate_rows), 'Exact duplicates across all fields', 'models')}</div>` +
      `<div class="grid-two">${panel('Order activity', source().kind === 'public' ? 'Daily purchase counts in the delivered-order modeling cohort.' : 'Observed daily row counts in the dataset.', windows + lineChart(visible), 'RECORDED DAYS', peak ? `The busiest date shown was ${peak.date}, with ${number(peak.count)} ${unit}. These counts only cover recorded activity.` : '')}${panel('Category mix', 'The longest bar represents the most common category shown. The labels come from the source.', bars(charts.categories), 'DATA DISTRIBUTION')}</div>` +
      `<div class="section-heading"><h2>Sample records</h2><p>First ${Math.min(12, p.preview?.length || 0)} rows · scroll to inspect all fields</p></div><section class="panel">${table(p.preview, null, 12)}</section>` +
      `<section class="panel space-top" id="field-quality"><div class="panel-head"><h2>Column quality</h2></div><div class="panel-body">${table(columns, null, columns.length)}${details('Numerical summaries', p.summary || {})}</div></section>` +
      note(source().description || 'Confirm the provenance and permitted use of uploaded data.')
    );
  }
  function sampleResult(task) {
    const pending = state.samplePending?.task === task;
    const result = state.sampleResults[task];
    const failure = state.sampleErrors[task];
    if (pending)
      return `<div class="sample-status" role="status"><span class="loader"></span><p>Loading the Olist sample and training three models in your browser…</p></div>`;
    if (failure) return `<div class="sample-error" role="alert">${esc(failure)} You can retry the comparison.</div>`;
    if (!result) return '';
    return `<section class="sample-result" id="sample-${task}" tabindex="-1"><div class="eyebrow">LIVE BROWSER SAMPLE RESULT</div><h3>${task === 'regression' ? 'Delivery-duration' : 'Late-delivery'} comparison complete</h3><p>${number(result.train_rows)} earlier training orders · ${number(result.test_rows)} later holdout orders · seed 42 · ${number(result.runtime_ms / 1000, 2)} seconds. ${task === 'regression' ? 'MAE and RMSE are in days.' : 'Precision and recall use late delivery as the positive class.'}</p>${modelTable(result)}${details('Sample split, algorithms and provenance', {split: result.split, model_definitions: result.model_definitions, provenance: result.provenance})}${limits(result.limitations)}</section>`;
  }
  function benchmarkFinding(task) {
    if (source().kind !== 'public') return '';
    const records = results()[task]?.models || [];
    const logistic = records.find(item => item.name === 'Logistic regression')?.metrics;
    if (task === 'classification' && logistic) {
      return `<p class="finding"><strong>${percent(logistic.recall)} recall · ${percent(logistic.precision)} precision</strong>
        Logistic regression flags most late orders, but most alerts are false alarms. <a href="#analyst?k=40">Test a fixed review budget →</a></p>`;
    }
    const best = records
      .filter(row => Number.isFinite(row.metrics?.mae))
      .sort((a, b) => a.metrics.mae - b.metrics.mae)[0];
    if (!best) return '';
    const unit = task === 'forecast' ? 'orders per day' : 'days';
    return `<p class="finding"><strong>${number(best.metrics.mae, 2)} ${unit} · lowest mean absolute error</strong>
      ${esc(best.name)} had the smallest average miss on this holdout. ${task === 'forecast' ? 'This measures one-day forecasts only.' : 'A lower error means a closer estimate of delivery duration.'}</p>`;
  }
  function comparisonCard(task, title, description) {
    const target = results()[task]?.target || (task === 'classification' ? 'delivery_late' : 'delivery_days');
    const browserTraining = state.replay && source().kind === 'public';
    const unavailable = state.replay && !browserTraining;
    return `<section class="model-card"><div class="eyebrow">${task === 'classification' ? 'BINARY CLASSIFICATION' : 'REGRESSION'}</div><h2>${title}</h2><p>${description}</p>${benchmarkFinding(task)}${browserTraining ? '<p class="sample-explainer">Train on 1,600 historical Olist orders and evaluate on 400 later orders, entirely in your browser. The full-data benchmark stays separate below.</p>' : unavailable ? '<p class="sample-explainer">This workspace contains recorded comparisons. Open the Olist example to train a small sample in your browser.</p>' : ''}<form data-form="train-${task}" class="model-controls"><div class="field"><label for="${task}-target">TARGET COLUMN${browserTraining ? ' · FIXED DEMO TARGET' : ''}</label><input id="${task}-target" name="target" value="${esc(target)}" required maxlength="128" ${state.replay ? 'readonly' : ''}></div>${unavailable ? button('view-comparison', 'View recorded comparison', true, `data-task="${task}"`) : `<button class="button primary" ${state.samplePending ? 'disabled' : ''}>${state.samplePending?.task === task ? 'Training sample…' : browserTraining ? 'Run sample comparison' : 'Run comparison'}</button>`}</form>${sampleResult(task)}</section>`;
  }
  function models() {
    return (
      heading(
        '02 / Model evaluation',
        'Model comparisons',
        'Compare classification and regression against simple baselines. Each result includes its data split and training method.',
        button('export-results', 'Export results'),
      ) +
      strip() +
      `<div class="model-intro">${comparisonCard('classification', source().kind === 'public' ? 'Will the order be late?' : 'Predict an outcome', 'Compare a majority baseline, logistic regression and a random forest on a binary target.')}${comparisonCard('regression', source().kind === 'public' ? 'How long will delivery take?' : 'Estimate a quantity', 'Compare a median baseline, ridge regression and a random forest on a numeric target.')}</div>` +
      inferencePanel() +
      (results().classification || results().regression
        ? taskResult(results().classification) + taskResult(results().regression)
        : panel(
            'Your experiment results',
            '',
            empty('No comparisons yet', 'Run a comparison above. Metrics and model assumptions will appear here.'),
          )) +
      note(
        'The initial delivery workflow excludes known post-outcome fields. Column-name checks cannot prove that arbitrary uploaded data are free from leakage. Confirm the prediction-time availability of every input.',
      )
    );
  }
  function forecast() {
    const f = results().forecast;
    const form = state.replay
      ? `<p class="sample-explainer">This is a saved historical forecast. Full-series retraining runs in the local Python app.</p>${button('view-forecast', 'View recorded forecast', true)}`
      : `<form data-form="forecast" class="model-controls"><div class="field"><label for="forecast-date">DATE COLUMN</label><input id="forecast-date" name="date_column" value="${esc(f?.date_column || 'purchase_date')}" maxlength="128" required></div><button class="button primary">Run forecast</button></form>`;
    let html =
      heading(
        '03 / Time series',
        'Daily order forecast',
        source().kind === 'public'
          ? 'Historical all-status order counts, January 2017–August 2018. This series differs from the delivered-order modeling cohort.'
          : 'Forecast daily row counts using only earlier observations. Compare the learned model with a weekly seasonal baseline.',
      ) +
      strip() +
      panel(
        'Forecast setup',
        'At least 84 calendar days are required. Verify that the extract contains complete history.',
        form,
        '14-DAY OUTPUT',
      );
    if (!f)
      return (
        html +
        panel(
          'Forecast results',
          '',
          empty(
            'No forecast recorded',
            'Run a forecast above to view the rolling one-day backtest and 14-day recursive projection.',
          ),
        )
      );
    const historyWindow = viewChoice('history', ['35', '14', '90']);
    const windows = options('history', 'Days of history', [
      ['35', '35 days'],
      ['14', '14 days'],
      ['90', '90 days'],
    ]);
    const joined = [
      ...(f.history || []).slice(-Number(historyWindow)).map(row => ({date: row.date, observed: row.count})),
      ...(f.forecast || []).map(row => ({...row, observed: null})),
    ];
    html += `<div class="space-top" id="recorded-forecast" tabindex="-1">${panel(
      'Observed history and projection',
      'Compare the last observed orders with the model’s projection. The outer lines mark exploratory uncertainty bands.',
      windows +
        lineChart(joined, [
          {key: 'observed', label: 'Observed', color: 'var(--blue)'},
          {key: 'predicted', label: 'Recursive forecast', color: 'var(--iris)', dashed: true},
          {key: 'lower', label: 'Exploratory lower band', color: 'var(--cyan)', width: 1},
          {key: 'upper', label: 'Exploratory upper band', color: 'var(--cyan)', width: 1},
        ]),
      '14 DAYS',
      f.interval?.warning || '',
    )}</div>`;
    html +=
      `<div class="grid-equal space-top">${panel(
        'Rolling one-day backtest',
        'Compare each forecast with the observed count as one new day becomes available. The closer the lines, the smaller the miss.',
        lineChart(f.backtest, [
          {key: 'actual', label: 'Actual', color: 'var(--blue)'},
          {key: 'predicted', label: 'Ridge prediction', color: 'var(--iris)'},
          {key: 'seasonal_naive', label: 'Weekly naive', color: 'var(--amber)', dashed: true},
        ]),
        '28-DAY HOLDOUT',
      )}${panel('Baseline comparison', 'Mean absolute error (MAE) and root mean squared error (RMSE) measure misses in daily order counts. Smaller is better.', benchmarkFinding('forecast') + modelTable(f), 'MAE / RMSE')}</div>` +
      details('Forecast values and bands', f.forecast) +
      details('Validation and interval method', {
        split: f.split,
        interval: f.interval,
        model_definitions: f.model_definitions,
      }) +
      limits(f.limitations);
    return html;
  }
  function segments() {
    const s = results().segments;
    let html =
      heading(
        '04 / Unsupervised exploration',
        'Clusters and unusual profiles',
        'K-means groups similar rows. Isolation Forest highlights unusual combinations of values for review.',
        button(
          state.replay ? 'view-segments' : 'run-segments',
          state.replay ? 'View recorded profiles' : 'Analyze profiles',
          true,
        ),
      ) + strip();
    if (!s)
      return (
        html +
        panel(
          'Profile analysis',
          '',
          empty('No analysis recorded', 'Analyze profiles to inspect clusters and unusual numeric records.'),
        )
      );
    html += `<div class="metrics" id="recorded-segments" tabindex="-1">${metric('Profiles analyzed', number(s.rows), 'Rows in the active dataset')}${metric('Clusters', number(s.cluster_count), 'Arbitrary K-means identifiers', 'segments')}${metric('Silhouette', number(s.silhouette, 3), 'Descriptive separation score', 'models')}${metric('Unusual profiles', number(s.anomaly_count), 'Isolation Forest flags', 'shield')}</div>`;
    const groups = s.clusters || [];
    const selected = viewChoice(
      'cluster',
      groups.map(row => String(row.cluster)),
    );
    const cluster = groups.find(row => String(row.cluster) === selected);
    const units =
      source().kind === 'public'
        ? {
            order_value: 'Order value (BRL)',
            freight_value: 'Freight (BRL)',
            promised_days: 'Promised days',
            items_count: 'Items per order',
          }
        : {};
    const means = cluster
      ? Object.entries(cluster.means || {}).map(([key, mean]) => ({
          feature: units[key] || key.replaceAll('_', ' '),
          mean,
        }))
      : [];
    const picker = options(
      'cluster',
      'Compare cluster means',
      groups.map(row => [String(row.cluster), `Group ${row.cluster}`]),
    );
    html += `<div class="grid-equal" id="cluster-summary">${panel('Cluster sizes', 'Group numbers identify similar records. Larger groups contain more records, regardless of outlier score.', bars(groups.map(row => ({category: `Group ${row.cluster}`, count: row.count}))), 'K-MEANS')}
      ${panel('Inside a cluster', 'Choose a group to inspect the average input values in their original units.', picker + table(means) + details('Inputs and exclusions', {features: s.features, algorithm: s.algorithm, excluded_features: s.excluded_features}), cluster ? `${number(cluster.count)} records` : '')}</div>`;
    html +=
      panel(
        'Records to investigate',
        'Rows with the highest anomaly scores. Each flag needs human review.',
        table((s.anomalies || []).map(row => ({row: row.row, score: row.score, flagged: row.flagged, ...row.values}))),
        'TOP RECORDED SCORES',
      ) + limits(s.limitations);
    return html;
  }
  function documentCards(documents) {
    if (!documents.length)
      return empty(
        'No documents listed',
        state.replay
          ? 'Try a keyword search to check for indexed excerpts in this workspace.'
          : 'Use Add document to index a file for search.',
      );
    return `<div class="document-list">${documents.map(doc => `<article class="document"><div class="doc-icon">${icon('knowledge')}</div><div><h3>${esc(doc.title || doc.filename)}</h3><p>${esc(doc.description || doc.source || 'Local document')}</p><div class="document-meta"><span>${esc(doc.filename || doc.id)}</span><span>·</span><span>${number(doc.chunks)} passages</span></div>${doc.excerpts ? details('Preview source text', doc.excerpts) : ''}</div></article>`).join('')}</div>`;
  }
  function queryExamples(inputId, examples) {
    return `<div class="example-search"><span>Try a search</span>${examples
      .map(
        ([label, query]) =>
          `<button type="button" class="button small" data-example-input="${inputId}" data-query="${esc(query)}">${esc(label)}</button>`,
      )
      .join('')}</div>`;
  }
  function knowledge() {
    return (
      heading(
        '06 / Grounded retrieval',
        'Document library',
        state.replay
          ? 'Search public review excerpts and supplied documentation with ranked keyword retrieval. Sources and passages remain visible.'
          : 'Search local documents with TF-IDF lexical retrieval. Sources and passages remain visible.',
        state.replay
          ? '<a class="button" href="#studies">View research studies →</a>'
          : button('upload-knowledge', 'Add document', true),
      ) +
      `<form data-form="search" class="knowledge-search"><label class="sr-only" for="document-search">Search documents</label><input class="search-input" id="document-search" name="query" placeholder="Search for validation, source data, policy…" value="${esc(state.searchQuery || '')}" required minlength="2"><button class="button primary">Search documents</button></form>` +
      queryExamples('document-search', [
        ['Delivery problems', 'delivery'],
        ['Validation', 'validation'],
        ['Forecasting', 'forecast'],
      ]) +
      (state.searchDone
        ? `<div class="section-heading"><h2>Retrieved passages</h2><p>${state.search.length} matches · ${state.replay ? 'ranked lexical matches' : 'TF-IDF lexical similarity'}</p></div><div class="search-results">${state.search.length ? state.search.map(hit => `<article class="search-result"><h3>${esc(hit.title)}</h3><p>${esc(hit.text)}</p><div class="search-result-meta">${esc(hit.section || '')} · ${esc(hit.source)}${hit.score !== undefined ? ` · score ${number(hit.score, 3)}` : ''}</div></article>`).join('') : empty('No supporting passage found', 'Try a more specific term or add a document that contains the information.')}</div>`
        : '') +
      `<div class="section-heading"><h2>Indexed sources</h2><p>${number(state.workspace.documents?.length || 0)} documents</p></div>` +
      documentCards(state.workspace.documents || []) +
      note(
        source().kind === 'public'
          ? 'The search covers the supplied excerpts. Open a source preview to check the context of a match.'
          : 'Any bundled demonstration policy is fictional. Treat retrieved text as evidence and verify it against the original source.',
      )
    );
  }
  function answerMarkup(response) {
    if (!response) return '';
    const calls = response.tool_calls || [],
      sources = response.sources || [];
    return `<div class="answer" id="report-result" tabindex="-1"><h2>Evidence report</h2><div class="answer-title"><span class="status-dot"></span>${response.mode === 'optional_llm' ? 'OPTIONAL MODEL SYNTHESIS' : 'EVIDENCE REPORT · NO LLM GENERATION'}</div><div class="answer-content">${esc(response.answer || 'No answer was returned.')}</div>${sources.length ? `<div class="evidence-list">${sources.map((item, i) => `<div class="evidence-item"><strong>[${i + 1}] ${esc(item.title || item.source || item.id)}</strong><br>${esc(item.section || '')} · ${item.url && /^https?:\/\//.test(item.url) ? `<a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">${esc(item.source || item.id)} ↗</a>` : esc(item.source || item.id)}</div>`).join('')}</div>` : ''}${calls.length ? `<h3>How this report was built</h3><ol class="report-steps">${calls.map(call => `<li>${esc(String(call.name || call.tool || 'Read evidence').replaceAll('_', ' '))}</li>`).join('')}</ol>` : ''}${details('Numerical and retrieval evidence', response.evidence || [])}${details('Tool trace', calls)}${details('Workflow', response.workflow || {})}${limits(response.limitations)}</div>`;
  }
  function ask() {
    const suggestions = [
      source().kind === 'public' ? 'Summarize this Olist workspace' : 'Summarize this workspace',
      'Compare the delivery model results',
      'What do customer reviews say about delivery problems?',
      'Show the historical order forecast',
    ];
    return (
      heading(
        '07 / Evidence reports',
        'Build an evidence report',
        'Choose a question or combine the workspace results. Inspect each source and download the report with its supporting evidence.',
        `${button('combined-report', 'Generate combined report', true)}${state.answer ? button('download-report', 'Download report') : ''}`,
      ) +
      `<div class="ask-layout"><section class="panel"><form class="ask-form" data-form="ask"><label class="code-label" for="question">YOUR QUESTION</label><textarea id="question" name="question" maxlength="2000" minlength="2" required placeholder="What do the recorded model results show?">${esc(state.question || '')}</textarea><div class="ask-form-footer"><p>${state.replay ? 'Your browser builds the report from saved results. No API key required.' : 'No API key required. Model generation is optional and off by default.'}</p><button class="button primary">Inspect evidence <span aria-hidden="true">↗</span></button></div><div class="suggestions">${suggestions.map(question => `<button type="button" class="suggestion" data-suggestion="${esc(question)}">${esc(question)}<span aria-hidden="true">↗</span></button>`).join('')}</div></form>${answerMarkup(state.answer)}</section><aside>${panel(
        'The evidence path',
        'What happens behind an answer.',
        [
          ['01', 'Understand the question', 'Choose a supported read-only analysis route.'],
          ['02', 'Read tools and sources', 'Use stored metrics, profile facts and retrieved passages.'],
          ['03', 'Compose and validate', 'Keep source references visible and acknowledge missing evidence.'],
        ]
          .map(
            ([n, title, text]) =>
              `<div class="method-step"><span class="method-number">${n}</span><div><h3>${title}</h3><p>${text}</p></div></div>`,
          )
          .join(''),
        'BOUNDED WORKFLOW',
      )}${note('Check the cited sources and limitations before drawing conclusions. Model associations cannot establish causality.')}</aside></div>`
    );
  }
  function repoButton(className = 'button') {
    const url = /^https:\/\/github\.com\//.test(state.config.github_url)
      ? state.config.github_url
      : 'https://github.com/JASHD12/datapilot';
    return `<a class="${className}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">View on GitHub <span aria-hidden="true">↗</span></a>`;
  }

  const datasetUrl = 'https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce';
  function attribution() {
    if (source().kind !== 'public') return '';
    return `<div class="source-attribution"><strong>Public data, visible provenance.</strong> Olist Brazilian e-commerce · historical 2016–2018 records · <a href="${datasetUrl}" target="_blank" rel="noopener noreferrer">Dataset and attribution ↗</a> · CC BY-NC-SA 4.0. This is an independent portfolio demonstration, not an Olist service.</div>`;
  }
  function inferencePanel() {
    const bundle = state.workspace.browser_models;
    if (!bundle?.classification || !bundle?.regression) return '';
    const c = bundle.classification;
    const defaults = {order_value: 120, freight_value: 20, promised_days: 14, items_count: 1};
    const names = {
      order_value: 'Order value (BRL)',
      freight_value: 'Freight (BRL)',
      promised_days: 'Promised days',
      items_count: 'Number of items',
    };
    const inputs = (c.features || Object.keys(defaults))
      .map(
        name =>
          `<div class="field"><label for="predict-${esc(name)}">${esc(names[name] || name)}</label><input id="predict-${esc(name)}" type="number" name="${esc(name)}" min="0" step="${name === 'items_count' ? '1' : '0.01'}" value="${esc(state.predictionInputs?.[name] ?? defaults[name] ?? 0)}" required></div>`,
      )
      .join('');
    let prediction = '';
    if (state.prediction)
      prediction = `<div class="prediction-output"><div><span>Uncalibrated late-delivery score</span><strong>${number(state.prediction.probability, 3)}</strong><small>Logistic regression · ${state.prediction.probability >= (c.threshold ?? 0.5) ? 'late flag' : 'on-time flag'} at threshold ${number(c.threshold ?? 0.5, 2)}</small></div><div><span>Delivery-duration estimate</span><strong>${number(state.prediction.duration, 2)} <small>days</small></strong><small>Ridge regression · historical model</small></div></div>${note(state.prediction.warning || 'This balanced classifier score is not a calibrated probability. These illustrative historical models were trained on delivered orders and do not represent canceled or undelivered orders.')}`;
    return `<section class="panel inference-panel"><div class="panel-head"><div><h2>Try an order prediction</h2><p class="panel-subtitle">Real trained linear models run in your browser. Inputs stay on your device.</p></div><span class="panel-tag">LIVE BROWSER INFERENCE</span></div><div class="panel-body"><form data-form="predict-order"><div class="prediction-fields">${inputs}</div><button class="button primary">Calculate prediction</button></form>${prediction}${details('Interactive model provenance', {classification: c.model || c.name || 'Logistic regression', regression: bundle.regression.model || bundle.regression.name || 'Ridge regression', cutoff: c.cutoff, metrics: c.metrics, limitations: c.limitations})}</div></section>`;
  }
  function predictOrder(values) {
    try {
      const bundle = state.workspace.browser_models;
      if (!bundle) throw new Error('No browser inference artifact is available for this workspace.');
      const cleaned = {};
      for (const name of bundle.classification.features) {
        const value = Number(values[name]);
        if (!Number.isFinite(value) || value < 0 || (name === 'items_count' && (!Number.isInteger(value) || value < 1)))
          throw new Error('Use nonnegative amounts and days, and a whole item count of at least one.');
        cleaned[name] = value;
      }
      const logit = linearPredict(bundle.classification, cleaned);
      const probability = logit >= 0 ? 1 / (1 + Math.exp(-logit)) : Math.exp(logit) / (1 + Math.exp(logit));
      const duration = linearPredict(bundle.regression, cleaned);
      const outside = (bundle.classification.features || []).filter((name, i) => {
        const range = bundle.classification.feature_ranges?.[name] || bundle.classification.feature_ranges?.[i];
        return (
          range && (cleaned[name] < Number(range.min ?? range[0]) || cleaned[name] > Number(range.max ?? range[1]))
        );
      });
      state.predictionInputs = cleaned;
      state.prediction = {
        probability,
        duration,
        warning: outside.length
          ? `Outside recorded training ranges: ${outside.join(', ')}. Extrapolated estimates may be unreliable.`
          : duration < 0
            ? 'The regression returned a negative duration. This is an invalid physical prediction and an example of model limitations.'
            : null,
      };
    } catch (error) {
      toast(error.message, true);
    }
  }
  function reviewAnalysis() {
    return state.workspace.review_analysis?.analysis || state.workspace.review_analysis || {};
  }
  function reviewChunks() {
    return (state.workspace.knowledge_chunks || []).filter(chunk => /review/i.test(`${chunk.source} ${chunk.title}`));
  }
  function reviews() {
    const a = reviewAnalysis();
    let html =
      heading(
        '05 / Review analysis',
        'Customer reviews',
        'Compare rating predictions and recurring complaints in Portuguese reviews. The labels come from star ratings, which only approximate sentiment.',
      ) + strip();
    if (!a.models?.length)
      return (
        html +
        panel(
          'Review analysis',
          '',
          empty(
            'No review experiment available',
            'Open the public Olist workspace to inspect review text and measured classification results.',
          ),
          '',
          '',
        ) +
        button('load-olist', 'Open Olist example', true)
      );
    const themes = a.complaint_themes || [];
    html += `<div class="metrics">${metric('Text reviews', number(a.labeled_rows ?? a.rows), 'Nonempty reviews in this experiment', 'knowledge')}${metric('Rating groups', number(a.labels?.length || 3), 'Negative 1–2 / neutral 3 / positive 4–5', 'segments')}${metric('Training reviews', number(a.train_rows ?? a.split?.train_rows), 'Earlier review period', 'models')}${metric('Holdout reviews', number(a.test_rows ?? a.split?.test_rows), 'Later review period', 'shield')}</div>`;
    const labelMetric = a.models.find(item => item.metrics?.macro_f1 !== undefined && /tf-idf/i.test(item.name));
    const finding = labelMetric
      ? `<p class="finding"><strong>${number(labelMetric.metrics.macro_f1, 4)} macro-F1</strong> The text model gives each rating group equal weight in this score. Compare the stricter split with repeated wording removed in <a href="#studies?cohort=novel_text_test">Studies →</a></p>`
      : '';
    html += `<div class="grid-equal">${panel('Rating-group model comparison', 'Vocabulary and model fit earlier reviews only.', finding + modelTable(a), 'HELD-OUT METRICS')}${panel(
      'Recurring complaint keywords',
      'Counts in low-rated reviews. Themes can overlap.',
      bars(
        themes.map(row => ({category: row.theme, count: row.count})),
        'category',
        'count',
        'reviews',
      ),
      'DESCRIPTIVE THEMES',
    )}</div>`;
    const matrix = a.confusion_matrix || [];
    if (matrix.length)
      html += panel(
        'Confusion matrix',
        '',
        studyConfusion(
          matrix,
          matrix.map((_, i) => a.labels?.[i] ?? String(i)),
        ),
        'CLASSIFICATION ERRORS',
      );
    html += `<form data-form="review-search" class="knowledge-search"><label class="sr-only" for="review-search">Search review excerpts</label><input class="search-input" id="review-search" name="query" placeholder="Search entrega, atraso, qualidade…" value="${esc(state.reviewSearch)}"><button class="button primary">Search excerpts</button></form>`;
    html += queryExamples('review-search', [
      ['Delivery', 'entrega'],
      ['Delay', 'atraso'],
      ['Quality', 'qualidade'],
    ]);
    const query = state.reviewSearch.trim();
    let chunks = query ? rankedSearch(query, reviewChunks()) : reviewChunks().slice(0, 6);
    if (!chunks.length && !query)
      chunks = (a.examples || [])
        .slice(0, 6)
        .map((row, i) => ({
          id: i,
          title: `Rating ${row.rating} / ${row.label || row.group || ''}`,
          text: row.text,
          source: 'Olist review excerpt',
          section: 'Published source sample',
        }));
    html +=
      `<div class="section-heading"><h2>Review excerpts</h2><p>${number(chunks.length)} shown · Portuguese source text</p></div>` +
      searchMarkup(chunks) +
      details('Review experiment design', {
        split: a.split,
        labels: a.labels,
        method: a.method,
        theme_method: a.theme_method,
      }) +
      limits(a.limitations) +
      attribution();
    return html;
  }
  function normalizedTerms(value) {
    return (
      String(value)
        .toLowerCase()
        .normalize('NFKD')
        .replace(/[\u0300-\u036f]/g, '')
        .match(/[\p{L}\p{N}]{2,}/gu) || []
    );
  }
  function rankedSearch(query, corpus = null, limit = 6) {
    const chunks = corpus || state.workspace.knowledge_chunks || [];
    let terms = [...new Set(normalizedTerms(query))];
    const translations = {
      delivery: ['entrega', 'atraso'],
      late: ['atraso', 'demora'],
      shipping: ['frete', 'entrega'],
      quality: ['qualidade', 'defeito'],
      refund: ['reembolso', 'devolucao'],
      damaged: ['quebrado', 'avariado'],
      reviews: ['avaliacao', 'entrega'],
    };
    terms = [...new Set(terms.flatMap(term => [term, ...(translations[term] || [])]))];
    const stop = new Set([
      'the',
      'and',
      'what',
      'which',
      'this',
      'that',
      'about',
      'with',
      'from',
      'does',
      'have',
      'show',
      'tell',
      'can',
      'you',
      'customer',
      'customers',
      'say',
    ]);
    terms = terms.filter(term => !stop.has(term));
    if (!terms.length) return [];
    const docs = chunks.map(chunk => ({
      chunk,
      tokens: normalizedTerms(`${chunk.title || ''} ${chunk.section || ''} ${chunk.text || ''}`),
    }));
    const average = docs.reduce((sum, row) => sum + row.tokens.length, 0) / Math.max(1, docs.length);
    const frequencies = Object.fromEntries(
      terms.map(term => [term, docs.filter(row => row.tokens.includes(term)).length]),
    );
    return docs
      .map(({chunk, tokens}) => {
        let score = 0;
        for (const term of terms) {
          const count = tokens.filter(token => token === term).length;
          if (!count) continue;
          const idf = Math.log(1 + (docs.length - frequencies[term] + 0.5) / (frequencies[term] + 0.5));
          score += (idf * count * 2.2) / (count + 1.2 * (0.25 + (0.75 * tokens.length) / Math.max(1, average)));
        }
        return {...chunk, score};
      })
      .filter(row => row.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, limit);
  }
  function searchMarkup(chunks) {
    if (!chunks?.length)
      return empty(
        'No supporting excerpt found',
        'Try a Portuguese source term such as entrega or a more specific method question.',
      );
    return `<div class="search-results">${chunks.map((hit, i) => `<article class="search-result"><h3>[${i + 1}] ${esc(hit.title || 'Source excerpt')}</h3><p>${esc(hit.text)}</p><div class="search-result-meta">${esc(hit.section || '')} · ${esc(hit.source || '')} ${hit.score !== undefined ? `· lexical score ${number(hit.score, 3)}` : ''}</div></article>`).join('')}</div>`;
  }
  function metricReport(result, title) {
    if (!result?.models?.length) return `${title}: no experiment is available.`;
    return `${title} — target ${result.target || 'rating group'}:\n${result.models
      .map(
        model =>
          `  ${model.name}: ${Object.entries(model.metrics || {})
            .map(([name, value]) => `${name}=${value === null ? 'unavailable' : number(value, 4)}`)
            .join(', ')}`,
      )
      .join('\n')}`;
  }
  function browserAnswer(question) {
    const query = question.toLowerCase(),
      r = results(),
      p = profile(),
      a = reviewAnalysis();
    const combined = /combined|complete report|workspace report/.test(query);
    const evidence = [],
      calls = [],
      paragraphs = [];
    const include = (name, data, text) => {
      paragraphs.push(text);
      evidence.push({tool: name, result: data});
      calls.push({name, arguments: {}, execution: 'browser read-only artifact tool'});
    };
    if (/cause|causal|prove|guarantee/.test(query)) {
      paragraphs.push(
        'This observational workspace cannot establish causality or guarantee an individual delivery. Predictions, correlations and review keywords support hypotheses and further investigation.',
      );
    } else {
      if (combined || /workspace|dataset|summary|summarize|how many|missing|data quality/.test(query))
        include(
          'read_dataset_profile',
          {rows: p.rows, columns: p.columns, missing_cells: p.missing_cells, source: source()},
          `Workspace: ${source().label}. ${number(p.rows)} modeled rows, ${number(p.columns ?? p.column_count)} columns and ${number(p.missing_cells)} missing cells. ${source().description || ''}`,
        );
      if (combined || /model|classification|regression|accuracy|auc|precision|recall|baseline|duration/.test(query)) {
        include(
          'read_model_results',
          {classification: r.classification, regression: r.regression},
          metricReport(r.classification, 'Late-delivery classification') +
            '\n\n' +
            metricReport(r.regression, 'Delivery-duration regression'),
        );
        paragraphs.push(
          'These fixed-model comparisons do not imply that the most complex model wins. Read class balance, temporal split and baseline errors before interpreting a score.',
        );
      }
      if (combined || /forecast|volume|next week|order count/.test(query)) {
        const f = r.forecast;
        include(
          'read_recorded_forecast',
          f ? {split: f.split, models: f.models, forecast: f.forecast} : null,
          f
            ? `${metricReport(f, 'Historical order-count forecast')}\nRecorded projection starts ${f.forecast?.[0]?.date || 'after the observed period'}: ${(
                f.forecast || []
              )
                .slice(0, 7)
                .map(row => `${row.date}: ${number(row.predicted, 1)} orders`)
                .join(
                  '; ',
                )}. These are historical projections following the recorded cutoff, not a forecast of current marketplace orders.`
            : 'No forecast is present in this workspace.',
        );
      }
      if (combined || /segment|cluster|outlier|anomal/.test(query))
        include(
          'read_operational_profiles',
          r.segments ? {clusters: r.segments.clusters, anomaly_count: r.segments.anomaly_count} : null,
          r.segments
            ? `${number(r.segments.rows)} order profiles were grouped into ${number(r.segments.cluster_count)} exploratory clusters. Isolation Forest flagged ${number(r.segments.anomaly_count)} unusual profiles. These are not verified fraud or seller-quality labels.`
            : 'No operational profile analysis is available.',
        );
      if (combined || /review|complaint|sentiment|feedback/.test(query)) {
        include(
          'read_review_analysis',
          {models: a.models, themes: a.complaint_themes, labeled_rows: a.labeled_rows},
          a.models?.length
            ? `${metricReport(a, 'Review rating-group classification')}\nLow-rating keyword themes: ${(a.complaint_themes || []).map(row => `${row.theme}: ${number(row.count)}`).join('; ')}. Themes may overlap, and rating groups are proxies for sentiment.`
            : 'No review experiment is available.',
        );
      }
      if ((combined || /sample|browser training/.test(query)) && Object.keys(state.sampleResults).length) {
        include(
          'read_live_browser_comparisons',
          state.sampleResults,
          'Live browser sample experiments — separate from the recorded full-data study:\n' +
            Object.values(state.sampleResults)
              .map(
                result =>
                  `${number(result.train_rows)} training / ${number(result.test_rows)} later holdout orders. ${metricReport(result, result.task + ' sample comparison')}`,
              )
              .join('\n\n'),
        );
      }
    }
    const complaintQuestion = /complaint|problem|negative review/.test(query);
    const corpus = complaintQuestion
      ? (state.workspace.knowledge_chunks || []).filter(
          hit => !String(hit.id || '').startsWith('review-') || hit.label === 'negative',
        )
      : null;
    const hits = rankedSearch(
      combined ? 'delivery delays entrega atraso dataset validation cohort' : question,
      corpus,
      4,
    );
    if (hits.length) {
      evidence.push(...hits);
      calls.push({
        name: 'search_public_evidence',
        arguments: {query: question},
        method: 'ranked lexical retrieval with documented English/Portuguese keyword expansion',
        result_count: hits.length,
      });
    }
    if (!paragraphs.length && hits.length)
      paragraphs.push(
        'Retrieved relevant source excerpts. The browser returns the evidence below; it does not generate an unsupported summary of documents.',
      );
    if (!paragraphs.length)
      paragraphs.push(
        'I could not find supporting evidence for that question. Ask about dataset quality, delivery-model metrics, the historical forecast, order profiles, review themes or indexed documentation.',
      );
    if (hits.length)
      paragraphs.push(
        'Source excerpts:\n' +
          hits.map((hit, i) => `[${i + 1}] ${hit.title} / ${hit.section || ''}: ${hit.text}`).join('\n\n'),
      );
    const sources = hits.map(hit => ({
      id: hit.id,
      title: hit.title,
      source: hit.source,
      section: hit.section,
      url: hit.source_url || hit.url || datasetUrl,
    }));
    if (calls.some(call => call.name.startsWith('read_'))) {
      sources.push({
        title: 'Versioned Olist experiment artifacts',
        source: 'olist-snapshot.json',
        section: 'Saved evaluations and data provenance',
        url: 'https://github.com/JASHD12/datapilot/blob/main/frontend/olist-snapshot.json',
      });
      paragraphs.push(
        `Numerical artifact source: [${sources.length}] Versioned Olist experiment artifacts. The tool trace exposes the exact values used.`,
      );
    }
    return {
      answer: paragraphs.join('\n\n'),
      mode: 'deterministic',
      workflow: 'Browser: route → read numerical artifacts → rank sources → compose evidence report',
      evidence,
      tool_calls: calls,
      sources,
      limitations: [
        'This report is deterministic; it does not use an LLM or make provider calls.',
        'Evaluation uses historical data and the supplied cohort. It does not establish current production performance.',
        'Review keyword counts are descriptive and may overlap. Associations are not causal explanations.',
      ],
    };
  }
  function downloadReport() {
    const response = browserAnswer('Generate combined report');
    const markdown = `# DataPilot — ${source().kind === 'public' ? 'Olist' : 'current'} workspace report\n\n${response.answer}\n\n## Limitations\n\n${response.limitations.map(item => '- ' + item).join('\n')}\n\n## Source\n\n${datasetUrl}\nCC BY-NC-SA 4.0. Independent portfolio demonstration.\n`;
    const url = URL.createObjectURL(new Blob([markdown], {type: 'text/markdown;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = source().kind === 'public' ? 'datapilot-olist-report.md' : 'datapilot-workspace-report.md';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function loadOlist() {
    try {
      const response = await fetch('./olist-snapshot.json');
      if (!response.ok) throw new Error('The Olist artifact is unavailable. Build scripts/build_olist_demo.py first.');
      clearSampleExperiments();
      state.workspace = await response.json();
      state.replay = true;
      state.answer = null;
      state.prediction = null;
      state.search = [];
      markConnection();
      render();
      toast('Historical Olist workspace opened. Browser tools are live; evaluations are saved.');
    } catch (error) {
      toast(error.message, true);
    }
  }

  function studyDoc(path, title) {
    return `<a class="button" href="https://github.com/JASHD12/datapilot/blob/main/${path}" target="_blank" rel="noopener noreferrer">${esc(title)} <span aria-hidden="true">↗</span></a>`;
  }
  function studyMetric(value) {
    return value === null || value === undefined ? '—' : number(value, 4);
  }
  function studyLoading(kind) {
    if (state.studies.status === 'idle' || state.studies.status === 'loading')
      return `<div class="study-loading" role="status"><span class="loader"></span><p>Opening the versioned experiment…</p></div>`;
    return `<div class="study-unavailable" role="alert"><h2>This study could not be opened.</h2><p>${esc(state.studies.errors[kind] || 'The experiment artifact is unavailable at this address.')}</p>${button('reload-studies', 'Retry loading studies', true)}</div>`;
  }
  function studyNotice(title, text) {
    return `<div class="study-notice" role="note"><strong>${esc(title)}</strong><p>${esc(text)}</p></div>`;
  }
  async function loadStudies() {
    if (state.studies.status === 'loading') return;
    state.studies.status = 'loading';
    state.studies.errors = {};
    const kinds = ['review', 'retrieval', 'generation'];
    const outcomes = await Promise.allSettled(
      kinds.map(async kind => {
        const response = await fetch(`./${kind}-study.json?v=0.7.0-e2c1e1e5`);
        if (!response.ok) throw new Error('The experiment artifact could not be downloaded.');
        const data = await response.json();
        if (data.schema_version !== 1) throw new Error('This experiment uses an unsupported artifact version.');
        return data;
      }),
    );
    outcomes.forEach((outcome, index) => {
      const kind = kinds[index];
      if (outcome.status === 'fulfilled') state.studies[kind] = outcome.value;
      else state.studies.errors[kind] = outcome.reason?.message || 'Loading failed.';
    });
    state.studies.status = 'ready';
    if (state.route === 'studies') render();
  }
  function studyConfusion(matrix, labels) {
    if (!Array.isArray(matrix) || !matrix.length)
      return empty('No confusion matrix', 'This evaluation has no confusion counts.');
    const max = Math.max(1, ...matrix.flat().map(Number).filter(Number.isFinite));
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="Confusion matrix"><table class="data-table confusion-table"><caption>Rows show actual ratings and columns show predictions. Darker cells indicate more reviews.</caption><thead><tr><th scope="col">Actual / predicted</th>${labels.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead><tbody>${matrix.map((row, i) => `<tr><th scope="row">${esc(labels[i])}</th>${row.map(value => `<td style="--cell-shade:${Math.min(1, Math.max(0, Number(value) / max)).toFixed(3)}">${number(value)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }
  function reviewStudy() {
    const data = state.studies.review;
    if (!data) return studyLoading('review');
    const cohort = state.studyCohort === 'novel_text_test' ? 'novel_text_test' : 'test';
    const evaluation = data.evaluations?.[cohort];
    const metrics = evaluation?.metrics || {},
      baseline = evaluation?.baseline_metrics || {},
      rawInterval = evaluation?.bootstrap_macro_f1;
    const interval =
      rawInterval?.available !== false && Number.isFinite(rawInterval?.lower) && Number.isFinite(rawInterval?.upper)
        ? rawInterval
        : null;
    const difference = evaluation?.bootstrap_macro_f1_difference;
    const splits = ['train', 'validation', 'test'].map(key => ({period: key, ...data.split?.[key]}));
    const splitTable = table(
      splits.map(split => ({
        period: split.period,
        rows: split.rows,
        from: String(split.start || '—').slice(0, 10),
        to: String(split.end || '—').slice(0, 10),
        negative: split.class_counts?.negative,
        neutral: split.class_counts?.neutral,
        positive: split.class_counts?.positive,
      })),
      ['period', 'rows', 'from', 'to', 'negative', 'neutral', 'positive'],
    );
    const rows = (data.candidates || []).map(model => ({
      candidate: model.name,
      selected: model.id === data.selected_model?.id ? 'Yes' : '',
      validation_macro_F1: studyMetric(model.validation?.macro_f1),
      validation_accuracy: studyMetric(model.validation?.accuracy),
    }));
    const perClass = (evaluation?.per_class || []).map(row => ({
      rating_group: row.label,
      precision: studyMetric(row.precision),
      recall: studyMetric(row.recall),
      F1: studyMetric(row.f1),
      reviews: row.support,
    }));
    return (
      `<div class="study-intro"><div><div class="eyebrow">01 / TEXT CLASSIFICATION</div><h2>${esc(data.title || 'Does the model generalize beyond familiar wording?')}</h2><p>${esc(data.question || 'Audit rating-group classification on later reviews and on previously unseen normalized wording.')}</p></div><span class="tag">RECORDED EXPERIMENT</span></div>` +
      studyNotice(
        'Retrospective study',
        'The Olist data and earlier holdout results were already inspected. Candidate selection uses the validation period only; this later test is a retrospective diagnostic, not pristine unseen research evidence.',
      ) +
      panel(
        'Choose the evaluation cohort',
        'The same selected model is evaluated on both cohorts.',
        `<div class="study-controls"><div class="field"><label for="study-review-cohort">TEST COHORT</label><select id="study-review-cohort" data-study-control="studyCohort"><option value="test" ${cohort === 'test' ? 'selected' : ''}>All later test reviews</option><option value="novel_text_test" ${cohort === 'novel_text_test' ? 'selected' : ''}>Wording unseen in train and validation</option></select></div></div><p class="study-caption">${cohort === 'test' ? 'Includes repeated wording, as found in the recorded dataset.' : 'Excludes test reviews whose normalized wording appeared in either earlier period. This is a subset diagnostic, not a new dataset.'}</p>`,
        'SAME MODEL / TWO COHORTS',
      ) +
      `<div class="study-metrics">${metric('Macro F1', studyMetric(metrics.macro_f1), 'Equal weight for all three rating groups', 'reviews')}${metric('Majority macro F1', studyMetric(baseline.macro_f1), 'Constant-class reference on this cohort', 'models')}${metric('Evaluation reviews', number(evaluation?.rows), 'Rows in the selected later cohort', 'database')}${metric('Accuracy', percent(metrics.accuracy), 'Read together with minority-class scores', 'shield')}</div>` +
      `<div class="grid-equal">${panel('Which groups does it miss?', 'Per-class results expose errors hidden by overall accuracy.', table(perClass, ['rating_group', 'precision', 'recall', 'F1', 'reviews']), 'CLASS-LEVEL ERRORS')}${panel('Where do mistakes go?', 'Inspect actual and predicted rating groups.', studyConfusion(evaluation?.confusion_matrix, data.labels || ['negative', 'neutral', 'positive']), 'CONFUSION MATRIX')}</div>` +
      (interval
        ? studyNotice(
            'Uncertainty from resampling review wording',
            `${number((interval.confidence ?? 0.95) * 100)}% bootstrap interval for macro F1: ${studyMetric(interval.lower)}–${studyMetric(interval.upper)}. Resampling unit: ${interval.unit || 'normalized text groups'}; ${number(interval.replicates)} replicates. ${difference?.available !== false && Number.isFinite(difference?.lower) && Number.isFinite(difference?.upper) ? ` Paired macro-F1 difference versus the majority baseline: ${studyMetric(difference.lower)}–${studyMetric(difference.upper)}.` : ''} This interval does not establish performance on another marketplace.`,
          )
        : '') +
      `<div class="grid-equal space-top">${panel('Model choice happens before the test', 'Predeclared feature representations compete on validation reviews.', table(rows, ['candidate', 'selected', 'validation_macro_F1', 'validation_accuracy']), 'VALIDATION ONLY')}${panel('Repeated wording audit', 'Counts describe overlap across the chronological boundary.', `<dl class="study-stat-list"><div><dt>Test reviews seen in earlier periods</dt><dd>${number(data.duplicates?.test_seen_before_rows)} <small>(${percent(data.duplicates?.test_seen_before_fraction)})</small></dd></div><div><dt>Validation reviews seen in training</dt><dd>${number(data.duplicates?.validation_seen_train_rows)}</dd></div><div><dt>Repeated rows within the test period</dt><dd>${number(data.duplicates?.within_test_repeated_rows)}</dd></div></dl><p class="study-caption">${esc(data.duplicates?.normalization || data.protocol?.normalization || 'Read the experiment protocol for normalization rules.')}</p>`, 'OVERLAP AUDIT')}</div>` +
      panel(
        'Chronological experiment design',
        'Vocabulary is fitted on training reviews; validation selects a candidate; test scores are reported afterward.',
        splitTable,
        'THREE TIME PERIODS',
      ) +
      panel(
        'What the experiment tells us',
        'Read the observed results alongside their scope.',
        `<ul class="study-findings">${(data.findings || []).map(finding => `<li>${esc(finding)}</li>`).join('')}</ul><p class="study-caption">Selected model: <strong>${esc(data.selected_model?.name || 'Unavailable')}</strong>. ${esc(data.selected_model?.selection_reason || data.protocol?.selection_rule || '')}</p>`,
        'FAILURES INCLUDED',
      ) +
      details('Model definitions and reproducibility', {
        source: data.source,
        protocol: data.protocol,
        candidates: data.candidates?.map(({validation, ...model}) => model),
        normalization: data.duplicates?.normalization,
      }) +
      limits(data.limitations) +
      `<div class="study-actions">${button('download-study-markdown', 'Download study report', true, 'data-study="review"')}${button('download-study-json', 'Download results JSON', false, 'data-study="review"')}${studyDoc('docs/REVIEW_STUDY.md', 'Reproduce the experiment')}</div>`
    );
  }
  function retrievalCases(data) {
    return (data.cases || []).filter(
      item =>
        item.split === state.studyQuestionSplit &&
        (state.studyQuestionLanguage === 'all' || item.language === state.studyQuestionLanguage) &&
        (state.studyQuestionKind === 'all' || item.answerable === (state.studyQuestionKind === 'answerable')),
    );
  }
  function passageFor(data, hit) {
    return {...(data.passages || []).find(item => item.id === hit.id), ...hit};
  }
  function retrievalHitMarkup(hits, data, caseItem = null) {
    if (!hits?.length) return empty('No passages returned', 'This method did not return a supporting passage.');
    return `<div class="search-results study-hits">${hits
      .map((raw, index) => {
        const hit = passageFor(data, raw);
        const relevant = caseItem?.relevant_ids?.includes(hit.id);
        return `<article class="search-result"><div class="study-hit-heading"><h3>${index + 1}. ${esc(hit.title || hit.id || 'Source passage')}</h3>${caseItem ? `<span class="tag ${relevant ? '' : 'neutral'}">${relevant ? 'SEED RELEVANT' : 'NOT LABELED RELEVANT'}</span>` : ''}</div><p>${esc(hit.text || 'Passage text is unavailable in this artifact.')}</p><div class="search-result-meta">${esc(hit.source || '')} · ${esc(hit.section || hit.id || '')} · ranking score ${studyMetric(hit.score)}${hit.source_url && /^https?:\/\//.test(hit.source_url) ? ` · <a href="${esc(hit.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>` : ''}</div></article>`;
      })
      .join('')}</div>`;
  }
  function retrievalMetrics(method, split) {
    const result = method?.[split] || {};
    const answerable = result.answerable || {};
    const abstention = result.abstention || {};
    return {
      method: method.label || method.id,
      recall_at_3: studyMetric(answerable.recall_at_3),
      MRR_at_3: studyMetric(answerable.mrr_at_3),
      nDCG_at_3: studyMetric(answerable.ndcg_at_3),
      unanswerable_abstention: studyMetric(
        abstention.unanswerable_abstain_rate ??
          abstention.unanswerable_abstention_rate ??
          abstention.unanswerable_rejection_rate ??
          abstention.specificity,
      ),
      answerable_coverage: studyMetric(abstention.answerable_accept_rate ?? abstention.answerable_coverage),
    };
  }
  function liveSemanticPanel(data) {
    const live = state.semantic,
      loading = live.status === 'loading',
      busy = loading || live.pending;
    const output = live.result;
    const status = loading
      ? live.progress || 'Downloading and opening the model…'
      : live.pending
        ? 'Encoding the query and ranking passages…'
        : live.status === 'ready'
          ? 'Model ready. Query encoding runs in this browser.'
          : 'Model not downloaded for this session.';
    return panel(
      'Try multilingual semantic search',
      'Run a new query against the same versioned passage corpus.',
      `<p class="study-caption">${esc(data.model?.download_notice || 'Optional first use downloads an open model of roughly 120 MB from Hugging Face. Encoding runs on your device; there is no paid model API. A slower connection or limited browser memory may prevent loading.')}</p><div class="study-actions">${button('load-semantic', live.status === 'ready' ? 'Reload local model' : loading ? 'Loading model…' : 'Load semantic model', true, busy ? 'disabled' : '')}${busy ? button('cancel-semantic', 'Cancel') : ''}</div><p class="semantic-status" id="semantic-status" role="status">${esc(status)}</p>${live.error ? `<p class="sample-error" role="alert">${esc(live.error)} You can retry loading. The recorded comparison and lexical workbench remain available.</p>` : ''}<form data-form="semantic-search" class="semantic-form"><div class="field"><label for="semantic-query">YOUR QUERY · ENGLISH OR PORTUGUESE</label><input id="semantic-query" name="query" maxlength="500" minlength="2" required value="${esc(live.query)}" placeholder="How do the models avoid using future information?"></div><div class="semantic-form-bottom"><div class="field"><label for="semantic-method">RETRIEVAL METHOD</label><select id="semantic-method" name="mode"><option value="hybrid" ${live.mode === 'hybrid' ? 'selected' : ''}>Hybrid: lexical + dense (experimental)</option><option value="dense" ${live.mode === 'dense' ? 'selected' : ''}>Dense embeddings</option></select></div><button class="button primary" ${live.status !== 'ready' || busy ? 'disabled' : ''}>Search passages</button></div></form>${live.modelInfo ? details('Browser encoder verification', {passages: live.modelInfo.corpusSize, minimum_reference_cosine: live.modelInfo.probeCosine, probe_checks: live.modelInfo.probeResults, vector_source: live.modelInfo.vectorSource, threshold_source: live.modelInfo.thresholdSource, development_thresholds: live.modelInfo.thresholds, interpretation: 'Three public tokenization/embedding checks verify compatibility. Live corpus and query vectors share this browser runtime; saved native-CPU scores may differ. This is not a retrieval-quality guarantee.'}) : ''}${output ? `<div class="semantic-result" id="semantic-result" tabindex="-1"><div class="eyebrow">LIVE BROWSER RETRIEVAL</div><h3>${output.abstained ? 'Insufficient support at the development threshold' : 'Ranked source passages'}</h3><p class="study-caption">${esc(output.method || live.mode)} · ${number(output.elapsed_ms / 1000, 2)} seconds. ${output.abstained ? 'The query was rejected at the development-selected threshold; no passage is presented as supporting evidence.' : 'Scores rank passages; they are not probabilities of truth.'} No answer generation is performed.</p>${retrievalHitMarkup(output.hits, data)}${details('Retrieval decision', {method: output.method, abstained: output.abstained, threshold: output.threshold, top_score: output.top_score, scope: output.scope})}</div>` : ''}`,
      'OPT-IN / ON YOUR DEVICE',
    );
  }
  function retrievalStudy() {
    const data = state.studies.retrieval;
    if (!data) return studyLoading('retrieval');
    const cases = retrievalCases(data),
      selected = cases.find(item => item.id === state.studyCaseId) || cases[0];
    const method = (data.methods || []).find(item => item.id === state.studyRetrievalMethod) || data.methods?.[0];
    const metrics = (data.methods || []).map(item => retrievalMetrics(item, state.studyQuestionSplit));
    const languages = [...new Set((data.cases || []).map(item => item.language))];
    const splitCount = (data.cases || []).filter(item => item.split === state.studyQuestionSplit).length;
    const result = selected?.results?.[method?.id];
    const hits = Array.isArray(result) ? result : result?.hits || [];
    const model = data.model || {};
    return (
      `<div class="study-intro"><div><div class="eyebrow">02 / MULTILINGUAL RETRIEVAL</div><h2>${esc(data.title || 'Which retrieval method finds the supporting passage?')}</h2><p>${esc(data.scope || 'Compare a lexical baseline, multilingual dense embeddings and hybrid retrieval on the same versioned corpus.')}</p></div><span class="tag">RECORDED EXPERIMENT</span></div>` +
      studyNotice(
        'Seed relevance judgments, open to review',
        data.benchmark?.annotation_status ||
          'These questions and passage judgments were authored with AI assistance. They have not been independently validated by a human reviewer.',
      ) +
      `<div class="study-actions">${button('reveal-semantic', 'Try browser semantic search', true)}<span class="study-caption">Optional model download; saved results below need no model.</span></div>` +
      `<div class="study-metrics">${metric('Indexed passages', number(typeof data.corpus?.chunks === 'number' ? data.corpus.chunks : data.passages?.length), 'Same corpus for every method', 'knowledge')}${metric('Development questions', number(data.benchmark?.dev_questions), 'Threshold selection uses this split', 'models')}${metric('Test questions', number(data.benchmark?.test_questions), 'Reported separately from development', 'shield')}${metric('Embedding dimensions', number(model.dimensions), 'Multilingual query and passage vectors', 'studies')}</div>` +
      panel(
        'Compare on the same questions',
        'Ranking quality is measured on answerable questions. Abstention is evaluated separately.',
        `<div class="study-controls"><div class="field"><label for="study-question-split">QUESTION SPLIT</label><select id="study-question-split" data-study-control="studyQuestionSplit"><option value="test" ${state.studyQuestionSplit === 'test' ? 'selected' : ''}>Test questions</option><option value="dev" ${state.studyQuestionSplit === 'dev' ? 'selected' : ''}>Development questions</option></select></div></div>${table(metrics, ['method', 'recall_at_3', 'MRR_at_3', 'nDCG_at_3', 'unanswerable_abstention', 'answerable_coverage'])}<p class="study-caption">${number(splitCount)} questions in the selected split. Method thresholds are chosen on development questions only. A better ranking score does not establish that a generated answer is correct.</p><dl class="study-definitions"><div><dt>Recall@3</dt><dd>Fraction of labeled relevant passages found in the first three results.</dd></div><div><dt>MRR@3</dt><dd>Reciprocal rank of the first relevant passage, averaged across queries.</dd></div><div><dt>nDCG@3</dt><dd>Ranking quality that rewards placing relevant passages near the top.</dd></div><div><dt>Abstention / coverage</dt><dd>Rejection of unanswerable questions / acceptance of answerable questions.</dd></div></dl>`,
        'LEXICAL / DENSE / HYBRID',
      ) +
      panel(
        'Inspect a benchmark question',
        'Switch methods to see the actual ranked passages and seed relevance labels.',
        `<div class="study-controls"><div class="field"><label for="study-question-language">LANGUAGE</label><select id="study-question-language" data-study-control="studyQuestionLanguage"><option value="all" ${state.studyQuestionLanguage === 'all' ? 'selected' : ''}>All languages</option>${languages.map(language => `<option value="${esc(language)}" ${state.studyQuestionLanguage === language ? 'selected' : ''}>${esc(language)}</option>`).join('')}</select></div><div class="field"><label for="study-question-kind">QUESTION TYPE</label><select id="study-question-kind" data-study-control="studyQuestionKind"><option value="all" ${state.studyQuestionKind === 'all' ? 'selected' : ''}>All questions</option><option value="answerable" ${state.studyQuestionKind === 'answerable' ? 'selected' : ''}>Answerable</option><option value="unanswerable" ${state.studyQuestionKind === 'unanswerable' ? 'selected' : ''}>Unanswerable</option></select></div><div class="field"><label for="study-retrieval-method">METHOD</label><select id="study-retrieval-method" data-study-control="studyRetrievalMethod">${(data.methods || []).map(item => `<option value="${esc(item.id)}" ${method?.id === item.id ? 'selected' : ''}>${esc(item.label || item.id)}</option>`).join('')}</select></div></div>${cases.length ? `<div class="field study-question-field"><label for="study-case">BENCHMARK QUESTION</label><select id="study-case" data-study-control="studyCaseId">${cases.map(item => `<option value="${esc(item.id)}" ${selected?.id === item.id ? 'selected' : ''}>${esc(item.query)}</option>`).join('')}</select></div><div class="study-question"><span class="tag ${selected.answerable ? '' : 'amber'}">${selected.answerable ? 'ANSWERABLE SEED QUESTION' : 'UNANSWERABLE SEED QUESTION'}</span><h3>${esc(selected.query)}</h3><p>${esc(selected.language)} · ${esc(selected.split)} · ${number(selected.relevant_ids?.length)} labeled relevant passages</p></div>${result ? `<p class="study-caption"><strong>Recorded decision: ${result.abstained ? 'abstained' : 'accepted'}.</strong> ${selected.answerable ? (result.abstained ? 'An answerable seed question was rejected.' : 'Read the ranked passages to check whether evidence was found.') : result.abstained ? 'The method rejected this unanswerable seed question.' : 'The method accepted a question labeled unanswerable: a seed false positive.'} ${esc(selected.judgment_note || '')}</p>` : ''}${retrievalHitMarkup(hits, data, selected)}${details('Recorded query decision', result)}` : empty('No questions match these filters', 'Choose another language or question type.')}`,
        'QUESTION EXPLORER',
      ) +
      `<div id="semantic-search-panel" tabindex="-1">${liveSemanticPanel(data)}</div>` +
      details('Model and benchmark protocol', {
        model: {
          id: model.id,
          revision: model.revision,
          license: model.license,
          browser_id: model.browser_id,
          browser_revision: model.browser_revision,
          dtype: model.dtype,
          dimensions: model.dimensions,
        },
        corpus: data.corpus,
        benchmark: data.benchmark,
        methods: data.methods?.map(item => ({
          id: item.id,
          label: item.label,
          parameters: item.parameters,
          threshold: item.threshold,
        })),
      }) +
      limits(data.limitations) +
      `<div class="study-actions">${button('download-study-markdown', 'Download study report', true, 'data-study="retrieval"')}${button('download-study-json', 'Download results JSON', false, 'data-study="retrieval"')}${studyDoc('docs/RETRIEVAL_STUDY.md', 'Reproduce the experiment')}</div>`
    );
  }
  function generationSourceLink(value) {
    try {
      const url = new URL(value);
      const allowed =
        (url.hostname === 'github.com' && url.pathname.startsWith('/JASHD12/datapilot/')) ||
        (['www.kaggle.com', 'kaggle.com'].includes(url.hostname) && url.pathname.startsWith('/datasets/olistbr/'));
      return url.protocol === 'https:' && allowed ? url.href : null;
    } catch {
      return null;
    }
  }
  function generationContexts(data, run) {
    if (Array.isArray(run?.contexts)) return run.contexts;
    return (run?.context_ids || []).map((id, index) => ({
      ...(data.passages || []).find(item => item.id === id),
      id,
      citation: `S${index + 1}`,
    }));
  }
  function generationEvidence(contexts, prefix) {
    if (!contexts?.length)
      return empty(
        'No source excerpts supplied',
        'The plain baseline receives only the question. A retrieval rejection also supplies no excerpts.',
      );
    return `<div class="generation-evidence">${contexts
      .map((item, index) => {
        const url = generationSourceLink(item.source_url);
        return `<article class="generation-source" id="${esc(prefix)}-${index + 1}"><div class="generation-source-head"><span class="tag">${esc(item.citation || `S${index + 1}`)}</span><h4>${esc(item.title || item.section || 'Source excerpt')}</h4></div><p>${esc(item.text || 'Excerpt text is not present in this artifact.')}</p><div class="search-result-meta">${esc(item.source || item.id || '')} · ${esc(item.section || '')}${url ? ` · <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Read source ↗</a>` : ''}</div></article>`;
      })
      .join('')}</div>`;
  }
  function generationOutput(run, title, raw = false) {
    const value = raw ? run?.raw_answer : run?.answer;
    return `<section class="generation-answer"><div class="eyebrow">${esc(title)}</div><div class="generation-answer-text">${esc(typeof value === 'string' && value.length ? value : 'No answer text was recorded.')}</div></section>`;
  }
  function generationMetricRows(data) {
    return (data.methods || []).map(method => {
      const result = method.splits?.[state.studyGenerationSplit] || {};
      return {
        method: method.title || method.id,
        questions: result.count,
        served_refusal_rate: studyMetric(result.served_refusal_rate),
        unanswerable_refusal_rate: studyMetric(result.unanswerable_abstain_rate),
        answerable_coverage: studyMetric(result.answerable_answer_rate),
        raw_invalid_citation_rate: studyMetric(result.invalid_citation_rate),
        raw_uncited_sentence_rate: studyMetric(result.uncited_sentence_response_rate),
        median_generation_ms: studyMetric(result.timings?.generation_ms?.median),
      };
    });
  }
  function liveGenerationPanel(data) {
    const live = state.generation,
      loading = live.status === 'loading',
      busy = loading || live.pending;
    const ready = live.status === 'ready',
      output = live.result;
    const status = loading
      ? live.progress || 'Checking the live service…'
      : live.pending
        ? live.progress || 'Cloudflare is retrieving sources and generating an answer…'
        : ready
          ? 'Live demo connected. Generate a question to call the hosted model.'
          : live.progress || 'Connect to check whether the live demo is available.';
    return panel(
      'Try a new grounded answer',
      'Generate from the same public source library, then inspect what the checks accept or block.',
      `<p class="study-caption">${esc(data.model?.display_name || data.model?.id || 'The language model')} runs on <strong>Cloudflare Workers AI</strong>. Clicking <strong>Generate with sources</strong> sends your question to Cloudflare for processing with the public demonstration passages. Use questions about this sample; do not enter personal or confidential information. The shared free daily allowance can run out. Saved results remain readable when live generation is unavailable.</p><div class="study-actions">${button('load-generation', ready ? 'Check connection again' : loading ? 'Checking connection…' : 'Connect to live demo', true, busy ? 'disabled' : '')}${busy ? button('cancel-generation', 'Stop waiting') : ''}</div><p class="semantic-status" id="generation-status" role="status">${esc(status)}</p>${live.error ? `<p class="sample-error" role="alert">${esc(live.error)} Reconnect to retry when the service is available. A service error is not a model refusal. Saved results remain available.</p>` : ''}<form data-form="grounded-generation" class="generation-form"><div class="field"><label for="generation-query">QUESTION · ENGLISH · PUBLIC DEMONSTRATION</label><textarea id="generation-query" name="question" minlength="2" maxlength="1000" required ${busy ? 'disabled' : ''} placeholder="Why can accuracy be misleading for late delivery?">${esc(live.query)}</textarea></div><div class="generation-form-bottom"><p class="study-caption">Answers are experimental. Citation-format checks do not verify the truth of a claim.</p><button class="button primary" ${!ready || busy ? 'disabled' : ''}>Generate with sources</button></div><div class="generation-suggestions"><button type="button" data-action="generation-example" data-example="supported" ${busy ? 'disabled' : ''}>Try a supported question ↗</button><button type="button" data-action="generation-example" data-example="unsupported" ${busy ? 'disabled' : ''}>Try an unsupported question ↗</button></div></form>${output ? `<div class="semantic-result" id="generation-result" tabindex="-1"><div class="study-hit-heading"><div><div class="eyebrow">LIVE HOSTED GENERATION</div><h3>${output.status === 'accepted' ? 'Passed citation-format checks' : output.status === 'abstained' ? 'Model reported insufficient evidence' : 'Generated draft withheld'}</h3></div><span class="tag ${output.status === 'accepted' ? '' : 'amber'}">${esc(output.status || 'UNKNOWN')}</span></div><p class="study-caption">Hosted generation call: ${number(output.timings?.generation_ms / 1000, 2)} s · server processing: ${number(output.timings?.total_ms / 1000, 2)} s. ${live.retrieval ? `Retrieval: ${number(live.retrieval.retrieval_ms, 2)} ms. ${live.retrieval.abstained ? 'Retrieval supplied no excerpts because the question was below its threshold.' : ''}` : ''} This live run is separate from the saved evaluation.</p>${generationOutput(output, 'ANSWER SHOWN TO THE VISITOR')}${details('Raw model output — unverified draft', output.raw_answer)}${details('Citation-format checks — not factual verification', output.checks)}${generationEvidence(output.contexts || [], 'generation-live-source')}${details('Model, timing and retrieval record', {model: output.model, prompt_version: output.prompt_version, service: live.modelInfo, timings: output.timings, usage: output.usage, completion: output.completion, retrieval: live.retrieval})}<div class="study-actions">${button('download-live-generation', 'Download this run JSON')}</div></div>` : ''}`,
      'OPT-IN / CLOUDFLARE HOSTED',
    );
  }
  function generationStudy() {
    const data = state.studies.generation;
    if (!data) return studyLoading('generation');
    const cases = (data.cases || []).filter(item => item.split === state.studyGenerationSplit);
    const selected = cases.find(item => item.id === state.studyGenerationCaseId) || cases[0];
    const method = (data.methods || []).find(item => item.id === state.studyGenerationMethod) || data.methods?.[0];
    const run = selected?.runs?.find(item => item.variant === method?.id || item.method === method?.id);
    const reviewed = data.benchmark?.human_review || {};
    const humanComplete =
      reviewed.status === 'human_review_complete' &&
      reviewed.metrics !== null &&
      reviewed.questions_reviewed === reviewed.questions_required &&
      reviewed.answers_reviewed === reviewed.answers_required;
    const questionsReviewed = reviewed.question_status === 'human_questions_reviewed';
    const reviewText = humanComplete
      ? 'A completed human review is recorded in this versioned artifact. Inspect its reviewer and fingerprints in the protocol.'
      : questionsReviewed
        ? 'The question labels have completed human review, but answer-level review is incomplete. The numerical checks below measure formatting and abstention; they do not establish factual support or answer quality.'
        : 'The seed questions and expected facts were authored with AI assistance. Human review is pending. The numerical checks below measure formatting and abstention; they do not establish factual support or answer quality.';
    return (
      `<div class="study-intro"><div><div class="eyebrow">03 / GROUNDED LANGUAGE GENERATION</div><h2>${esc(data.title || 'Does source evidence make a generated answer safer?')}</h2><p>${esc(data.scope || 'Compare an actual language-model baseline with source-grounded generation and a structural citation gate.')}</p></div><span class="tag">SAVED ACTUAL MODEL RUNS</span></div>` +
      studyNotice(
        humanComplete
          ? 'Human review recorded'
          : questionsReviewed
            ? 'Human answer review pending'
            : 'Human review pending',
        reviewText,
      ) +
      `<div class="study-actions">${button('reveal-generation', 'Try live generation', true)}${studyDoc('docs/GENERATION_REVIEW.md', 'Review the evaluation questions')}</div>` +
      `<div class="study-metrics">${metric('Language model', data.model?.display_name || data.model?.id || 'Recorded model', 'Pretrained model; no fine-tuning', 'models')}${metric('Development questions', number(data.benchmark?.dev_questions), 'Exploratory seed suite', 'studies')}${metric('Test questions', number(data.benchmark?.test_questions), 'Reported separately', 'shield')}${metric('Human answer quality', humanComplete ? 'Review recorded' : 'Not measured', 'Never inferred from citation format', 'knowledge')}</div>` +
      panel(
        'Compare the same model and questions',
        'The validated method applies a gate to the grounded draft; it does not generate a second answer.',
        `<div class="study-controls"><div class="field"><label for="generation-split">QUESTION SPLIT</label><select id="generation-split" data-study-control="studyGenerationSplit"><option value="test" ${state.studyGenerationSplit === 'test' ? 'selected' : ''}>Test questions</option><option value="dev" ${state.studyGenerationSplit === 'dev' ? 'selected' : ''}>Development questions</option></select></div></div>${table(generationMetricRows(data), ['method', 'questions', 'served_refusal_rate', 'unanswerable_refusal_rate', 'answerable_coverage', 'raw_invalid_citation_rate', 'raw_uncited_sentence_rate', 'median_generation_ms'])}<p class="study-caption">Rates range from 0 to 1. Refusal counts use the exact INSUFFICIENT_EVIDENCE marker or a validation block; natural-language refusals in the plain baseline are not semantically scored. ${questionsReviewed ? 'Question answerability labels and source matches were reviewed by the project owner; generated answers still require their own review.' : 'Question answerability labels are provisional until human review.'} Service failures are reported separately and excluded from answer-quality rates. Citation-error columns inspect raw drafts: withholding a draft changes served refusals, not the original errors. Median generation time covers this split's recorded runs; postprocessing reuses the grounded generation.</p><dl class="study-definitions"><div><dt>Plain baseline</dt><dd>The question alone, with no retrieved evidence.</dd></div><div><dt>Grounded generation</dt><dd>Retrieved excerpts plus instructions to cite sources and abstain when evidence is insufficient.</dd></div><div><dt>Grounded + validation</dt><dd>The same draft checked for source IDs and uncited sentences. Failed drafts are withheld.</dd></div><div><dt>Human factual review</dt><dd>A person must judge whether claims are supported and citations point to the right evidence. Formatting cannot establish this.</dd></div></dl>`,
        'MODEL OUTPUT / SERVED OUTPUT',
      ) +
      panel(
        'Inspect a recorded answer',
        'Read the raw output alongside the answer that this method would show.',
        `<div class="study-controls"><div class="field"><label for="generation-method">METHOD</label><select id="generation-method" data-study-control="studyGenerationMethod">${(data.methods || []).map(item => `<option value="${esc(item.id)}" ${method?.id === item.id ? 'selected' : ''}>${esc(item.title || item.id)}</option>`).join('')}</select></div></div>${cases.length ? `<div class="field study-question-field"><label for="generation-case">EVALUATION QUESTION</label><select id="generation-case" data-study-control="studyGenerationCaseId">${cases.map(item => `<option value="${esc(item.id)}" ${selected?.id === item.id ? 'selected' : ''}>${esc(item.question)}</option>`).join('')}</select></div><div class="study-question"><span class="tag ${selected.answerable ? '' : 'amber'}">${questionsReviewed ? (selected.answerable ? 'ANSWERABLE · LABEL REVIEWED' : 'UNANSWERABLE · LABEL REVIEWED') : selected.answerable ? 'PROVISIONALLY ANSWERABLE' : 'PROVISIONALLY UNANSWERABLE'}</span><h3>${esc(selected.question)}</h3><p>${esc(selected.split)} · ${esc(selected.category)} · ${questionsReviewed ? 'Question and source matches reviewed by project owner' : esc(selected.annotation_status || 'pending_human_review')}</p></div>${run ? `<p class="study-caption"><strong>Recorded decision: ${esc(run.status || 'unvalidated')}.</strong> Generation ${number(run.timings?.generation_ms / 1000, 2)} s · total ${number(run.timings?.total_ms / 1000, 2)} s. ${run.reuse_of ? 'This method reuses the grounded draft; it is not another model call.' : ''}</p><div class="generation-answers">${generationOutput(run, 'RAW MODEL OUTPUT — UNVERIFIED', true)}${generationOutput(run, 'ANSWER THIS METHOD SHOWS')}</div>${details('Recorded citation-format checks', run.checks)}${generationEvidence(generationContexts(data, run), 'generation-saved-source')}${details('Expected facts and review status', {expected_facts: selected.expected_facts, relevant_passage_ids: selected.relevant_passage_ids, question_review: reviewed, answer_review: selected.review ?? null, interpretation: questionsReviewed ? 'The project owner reviewed question labels and source matches. This does not establish the quality or factual support of generated answers.' : 'Expected facts are AI-authored seed labels pending human review. They are not an automatic correctness score.'})}` : empty('No model output recorded', 'Reproduce the study to generate this run.')}` : empty('No questions in this split', 'Choose another question split.')}`,
        'RECORDED ANSWER EXPLORER',
      ) +
      `<div id="generation-live-panel" tabindex="-1">${liveGenerationPanel(data)}</div>` +
      details('Model, generation and review protocol', {
        model: data.model,
        run_metadata: data.run_metadata,
        corpus: data.corpus,
        benchmark: data.benchmark,
        methods: data.methods?.map(item => ({
          id: item.id,
          title: item.title,
          parameters: item.parameters,
          counts: item.counts,
          timings: item.timings,
        })),
      }) +
      limits(data.limitations) +
      `<div class="study-actions">${button('download-study-markdown', 'Download study report', true, 'data-study="generation"')}${button('download-study-json', 'Download results JSON', false, 'data-study="generation"')}${studyDoc('docs/GENERATION_STUDY.md', 'Reproduce the experiment')}</div>`
    );
  }
  function studies() {
    return (
      heading(
        '08 / Research studies',
        'Research studies',
        'Inspect the methods, error cases and measured results for each experiment. Download a report or reproduce the analysis.',
        studyDoc('docs/WALKTHROUGH.md', 'Technical walkthrough'),
      ) +
      `<div class="study-tabs" role="group" aria-label="Choose a research study"><button class="study-tab ${state.studyTab === 'review' ? 'active' : ''}" data-action="study-tab" data-tab="review" aria-pressed="${state.studyTab === 'review'}">01 <span>Review classification</span></button><button class="study-tab ${state.studyTab === 'retrieval' ? 'active' : ''}" data-action="study-tab" data-tab="retrieval" aria-pressed="${state.studyTab === 'retrieval'}">02 <span>Multilingual retrieval</span></button><button class="study-tab ${state.studyTab === 'generation' ? 'active' : ''}" data-action="study-tab" data-tab="generation" aria-pressed="${state.studyTab === 'generation'}">03 <span>Grounded generation</span></button></div><div class="study-content" id="study-content">${state.studyTab === 'generation' ? generationStudy() : state.studyTab === 'retrieval' ? retrievalStudy() : reviewStudy()}</div>`
    );
  }
  function studyExport(kind) {
    const data = state.studies[kind];
    if (!data) throw new Error('Open the study before downloading its results.');
    if (kind === 'review' || kind === 'generation') return data;
    const {passage_embeddings, lexical_index, ...result} = data;
    const {probe, ...model} = result.model || {};
    return {...result, model, embedding_artifact: 'retrieval-study.json (vectors omitted from this results download)'};
  }
  function generationStudyMarkdown(data) {
    const textBlock = value =>
      String(value ?? 'No text recorded.')
        .split('\n')
        .map(line => '    ' + line)
        .join('\n');
    const review = data.benchmark?.human_review || {};
    const questionsReviewed = review.question_status === 'human_questions_reviewed';
    return `# ${data.title}\n\n${data.scope}\n\nQuestion review: ${questionsReviewed ? 'Project owner reviewed the question labels and source matches' : 'Pending human review'}. Generated-answer review: ${review.status === 'human_review_complete' ? 'Complete; inspect the versioned review record' : 'Pending; factual answer quality has not been measured'}. Citation-format checks do not establish factual support.\n\n## Model\n\n${JSON.stringify(data.model, null, 2)}\n\n## Recorded comparison\n\n${(data.methods || []).map(method => `### ${method.title || method.id}\n\n${JSON.stringify({splits: method.splits, timings: method.timings}, null, 2)}`).join('\n\n')}\n\n## Recorded answers\n\n${(data.cases || []).map(item => `### ${item.id} / ${item.split}\n\n${item.question}\n\n${questionsReviewed ? 'Reviewed question label' : 'Provisional question label'}: ${item.answerable ? 'answerable' : 'unanswerable'}. Question review: ${questionsReviewed ? 'Project owner review recorded' : 'pending'}. Generated-answer review: ${item.review ? 'see JSON review record' : 'pending'}.\n\n${(item.runs || []).map(run => `**${run.variant} / ${run.status}**\n\nRaw model output:\n\n${textBlock(run.raw_answer)}\n\nServed answer:\n\n${textBlock(run.answer)}\n\nChecks: ${JSON.stringify(run.checks)}\n\nTimings: ${JSON.stringify(run.timings)}\n\nContext IDs: ${(run.context_ids || run.contexts?.map(context => context.id) || []).join(', ')}`).join('\n\n')}`).join('\n\n')}\n\n## Limitations\n\n${(data.limitations || []).map(item => '- ' + item).join('\n')}\n\nReview instructions: https://github.com/JASHD12/datapilot/blob/main/docs/GENERATION_REVIEW.md\n\nReproduction: https://github.com/JASHD12/datapilot/blob/main/docs/GENERATION_STUDY.md\n`;
  }
  function downloadStudy(kind, format) {
    try {
      const data = studyExport(kind);
      const body =
        format === 'json'
          ? JSON.stringify(data, null, 2)
          : kind === 'generation'
            ? generationStudyMarkdown(data)
            : kind === 'review'
              ? `# ${data.title}\n\n${data.question}\n\n## Protocol\n\nRetrospective chronological study. Candidate selection uses validation only. Test results were already inspected in earlier work; this is not pristine unseen research evidence.\n\nSelected model: ${data.selected_model?.name}\n\n## Results\n\n${Object.entries(
                  data.evaluations || {},
                )
                  .map(
                    ([cohort, result]) =>
                      `### ${cohort}\n\nReviews: ${result.rows}\nMacro F1: ${result.metrics?.macro_f1}\nMajority macro F1: ${result.baseline_metrics?.macro_f1}\nAccuracy: ${result.metrics?.accuracy}`,
                  )
                  .join(
                    '\n\n',
                  )}\n\n## Findings\n\n${(data.findings || []).map(item => '- ' + item).join('\n')}\n\n## Limitations\n\n${(data.limitations || []).map(item => '- ' + item).join('\n')}\n\nSource: ${data.source?.source_url || datasetUrl}\n\nFull experiment: https://github.com/JASHD12/datapilot/blob/main/docs/REVIEW_STUDY.md\n`
              : `# ${data.title}\n\n${data.scope}\n\n${data.benchmark?.annotation_status}\n\n## Retrieval comparison\n\n${(data.methods || []).map(method => `### ${method.label || method.id}\n\n${['dev', 'test'].map(split => `${split}: ${JSON.stringify(retrievalMetrics(method, split))}`).join('\n\n')}`).join('\n\n')}\n\n## Limitations\n\n${(data.limitations || []).map(item => '- ' + item).join('\n')}\n\nFull experiment: https://github.com/JASHD12/datapilot/blob/main/docs/RETRIEVAL_STUDY.md\n`;
      const url = URL.createObjectURL(
        new Blob([body], {type: format === 'json' ? 'application/json' : 'text/markdown;charset=utf-8'}),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = `datapilot-${kind}-study.${format === 'json' ? 'json' : 'md'}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      toast(error.message, true);
    }
  }
  function semanticProgress(value) {
    if (typeof value === 'string') return value;
    const status = value?.status || 'Loading model';
    return `${status}${value?.file ? ' · ' + String(value.file).split('/').pop() : ''}${Number.isFinite(value?.progress) ? ' · ' + Math.round(value.progress) + '%' : ''}`;
  }
  function updateSemanticProgress(value, requestId) {
    if (requestId !== semanticRequestId) return;
    state.semantic.progress = semanticProgress(value);
    const status = $('#semantic-status');
    if (status) status.textContent = state.semantic.progress;
  }
  async function loadSemantic() {
    if (state.semantic.status === 'loading' || state.semantic.pending) return;
    const id = ++semanticRequestId;
    semanticClient?.cancel();
    semanticClient = null;
    state.semantic = {
      ...state.semantic,
      status: 'loading',
      progress: 'Opening the optional browser encoder…',
      error: null,
      result: null,
      modelInfo: null,
    };
    render();
    let timer;
    try {
      const module = await import('./semantic-search.js');
      if (id !== semanticRequestId) return;
      semanticClient = new module.SemanticSearch(
        new URL('./retrieval-study.json?v=0.7.0-e2c1e1e5', document.baseURI).href,
      );
      const info = await Promise.race([
        semanticClient.load(progress => updateSemanticProgress(progress, id)),
        new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error('Model loading exceeded the three-minute browser limit.')), 180000);
        }),
      ]);
      if (id !== semanticRequestId) return;
      state.semantic.status = 'ready';
      state.semantic.progress = 'Model ready. Query encoding runs in this browser.';
      state.semantic.modelInfo = info;
      toast('Semantic model ready. You can now search the passage corpus.');
    } catch (error) {
      if (id === semanticRequestId) {
        semanticClient?.cancel();
        state.semantic.status = 'error';
        state.semantic.error = error.message || 'The browser model could not be opened.';
      }
    } finally {
      clearTimeout(timer);
      if (id === semanticRequestId && state.route === 'studies' && state.studyTab === 'retrieval') render();
    }
  }
  function cancelSemantic() {
    semanticRequestId += 1;
    semanticClient?.cancel();
    semanticClient = null;
    state.semantic = {
      ...state.semantic,
      status: 'idle',
      pending: false,
      progress: 'Model operation canceled.',
      error: null,
      modelInfo: null,
    };
    render();
    toast('Semantic operation canceled. Recorded study results are still available.');
  }
  async function runSemanticSearch(data) {
    if (state.semantic.status !== 'ready' || !semanticClient) return toast('Load the semantic model before searching.');
    if (state.semantic.pending) return;
    const query = String(data.query || '').trim(),
      mode = data.mode === 'dense' ? 'dense' : 'hybrid';
    if (query.length < 2 || query.length > 500) return toast('Enter a query between 2 and 500 characters.', true);
    const id = ++semanticRequestId;
    state.semantic = {...state.semantic, query, mode, pending: true, error: null, result: null};
    render();
    let timer;
    try {
      const result = await Promise.race([
        semanticClient.search(query, {mode, limit: 4, onProgress: progress => updateSemanticProgress(progress, id)}),
        new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error('The query exceeded the one-minute browser limit.')), 60000);
        }),
      ]);
      if (id !== semanticRequestId) return;
      state.semantic.result = result;
    } catch (error) {
      if (id === semanticRequestId) {
        semanticClient?.cancel();
        semanticClient = null;
        state.semantic.status = 'error';
        state.semantic.error = error.message || 'The query could not be processed.';
      }
    } finally {
      clearTimeout(timer);
      if (id === semanticRequestId) {
        state.semantic.pending = false;
        if (state.route === 'studies' && state.studyTab === 'retrieval') {
          render();
          if (state.semantic.result) revealResult('semantic-result');
        }
      }
    }
  }

  function updateGenerationProgress(value, requestId) {
    if (requestId !== generationRequestId) return;
    state.generation.progress = semanticProgress(value);
    const status = $('#generation-status');
    if (status) status.textContent = state.generation.progress;
  }
  async function loadGeneration() {
    if (state.generation.status === 'loading' || state.generation.pending) return;
    const id = ++generationRequestId;
    generationClient?.dispose();
    generationClient = null;
    state.generation = {
      ...state.generation,
      status: 'loading',
      progress: 'Checking the live service…',
      error: null,
      result: null,
      retrieval: null,
      modelInfo: null,
    };
    render();
    let timer;
    try {
      const module = await import('./generation.js?v=0.7.0-e2c1e1e5');
      if (id !== generationRequestId) return;
      generationClient = new module.GenerationClient();
      const info = await Promise.race([
        generationClient.load(progress => updateGenerationProgress(progress, id)),
        new Promise((_, reject) => {
          timer = setTimeout(() => reject(new Error('The service check exceeded 15 seconds.')), 15000);
        }),
      ]);
      if (id !== generationRequestId) return;
      state.generation = {
        ...state.generation,
        status: 'ready',
        progress: 'Live demo connected. Generating sends your question to Cloudflare.',
        modelInfo: info,
      };
      toast('Live demo connected. Try a question about the public sources.');
    } catch (error) {
      if (id === generationRequestId) {
        generationClient?.cancel();
        generationClient = null;
        state.generation = {
          ...state.generation,
          status: 'error',
          error: error.message || 'The live service could not be reached.',
          pending: false,
          result: null,
          retrieval: null,
        };
      }
    } finally {
      clearTimeout(timer);
      if (id === generationRequestId && state.route === 'studies' && state.studyTab === 'generation') render();
    }
  }
  function cancelGeneration(shouldRender = true) {
    generationRequestId += 1;
    generationClient?.cancel();
    generationClient = null;
    state.generation = {
      ...state.generation,
      status: 'idle',
      pending: false,
      progress: 'Stopped waiting. A request already sent may still finish on Cloudflare. Reconnect to try again.',
      error: null,
      result: null,
      retrieval: null,
      modelInfo: null,
    };
    if (shouldRender) render();
  }
  async function runGeneration(data) {
    if (state.generation.status !== 'ready' || !generationClient)
      return toast('Connect to the live demo before generating an answer.');
    if (state.generation.pending) return;
    const question = String(data.question || '').trim();
    if (question.length < 2 || question.length > 1000)
      return toast('Enter a question between 2 and 1,000 characters.', true);
    const id = ++generationRequestId;
    state.generation = {
      ...state.generation,
      query: question,
      pending: true,
      progress: 'Sending the question to Cloudflare for retrieval and generation…',
      error: null,
      result: null,
      retrieval: null,
    };
    render();
    let timer;
    try {
      const result = await Promise.race([
        generationClient.generate(question, [], 'grounded', progress => updateGenerationProgress(progress, id)),
        new Promise((_, reject) => {
          timer = setTimeout(
            () => reject(new Error('No answer arrived within one minute. The remote request may still finish.')),
            60000,
          );
        }),
      ]);
      if (id !== generationRequestId) return;
      state.generation.result = result;
      state.generation.retrieval = result.retrieval || null;
    } catch (error) {
      if (id === generationRequestId) {
        generationClient?.cancel();
        generationClient = null;
        state.generation = {
          ...state.generation,
          status: 'error',
          error: error.message || 'The answer could not be generated.',
          result: null,
        };
      }
    } finally {
      clearTimeout(timer);
      if (id === generationRequestId) {
        state.generation.pending = false;
        if (state.route === 'studies' && state.studyTab === 'generation') {
          render();
          if (state.generation.result) revealResult('generation-result');
        }
      }
    }
  }
  function downloadLiveGeneration() {
    if (!state.generation.result) return;
    const body = {
      question: state.generation.query,
      run: state.generation.result,
      retrieval: state.generation.retrieval,
      review: null,
      annotation_status: 'not_human_reviewed',
      scope:
        'A live Cloudflare-hosted run, separate from the saved evaluation. Citation-format checks do not establish factual support.',
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(body, null, 2)], {type: 'application/json'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'datapilot-live-generation.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // This case study describes the published Olist experiments, even in a local workspace.
  // Source links beside each result point to the matching protocol, report and test.
  const pathsByRole = {
    ai: {
      title: 'AI engineering',
      question: 'Should a fine-tuned model choose the tools?',
      decision:
        'Route supported questions through typed rules. Use retrieval for source passages and check every proposed tool call before execution.',
      finding: '270 vs 185',
      unit: 'exact plans out of 300 synthetic questions',
      result:
        'Rules matched 270 expected plans. After LoRA fine-tuning on 1,500 examples, Qwen2.5-0.5B matched 185. The fine-tuned planner stayed out of the public route.',
      limit:
        'Synthetic questions underrepresent real phrasing. Evaluate paraphrases and unsupported questions with independent human labels before promotion.',
      demo: ['#evaluations', 'Compare planner and retrieval runs'],
      source: ['training/evaluate.py', 'Planner evaluation'],
      test: 'tests/test_planner_training.py',
      report: 'docs/PLANNER_MODEL.md',
    },
    ml: {
      title: 'Machine learning',
      question: 'Will the training and serving paths agree?',
      decision:
        'Train on past orders whose outcomes were known before the cutoff. Export the same four inputs, coefficients and scaling for the API and browser.',
      finding: '400 orders',
      unit: 'checked for prediction parity',
      result:
        'The parity test compares logistic probabilities and ridge estimates across the full 400-order sample. The original training split retained 75,128 orders after excluding 2,048 pending labels.',
      limit:
        'Matching two implementations cannot prove accuracy on later orders. Add a later holdout and check calibration by month.',
      demo: ['#models', 'Train and score in the browser'],
      source: ['src/datapilot/serving/bundle.py', 'Serving bundle'],
      test: 'tests/test_serving.py',
      report: 'docs/SERVING.md',
    },
    data: {
      title: 'Data science',
      question: 'Which orders should a team review first?',
      decision:
        'Compare rankings under the same review budget. Count late deliveries among the first 40 orders in each queue and include a random baseline.',
      finding: '6 vs 1',
      unit: 'late deliveries found in 40 reviews',
      result:
        'The shortest promised delivery window found six of the eleven late orders. Logistic regression found one. Random selection would find 1.1 on average.',
      limit:
        'A sample of 400 orders is small. Repeat on later periods and measure whether staff intervention changes outcomes.',
      demo: ['#analyst?k=40', 'Change the review budget'],
      source: ['src/datapilot/analyst/tools.py', 'Queue calculation'],
      test: 'tests/test_readme_numbers.py',
      report: 'docs/ANALYST.md',
    },
    software: {
      title: 'Software engineering',
      question: 'How does the service bound a request?',
      decision:
        'Accept a typed FastAPI request, bind parameters to fixed SQL and check exceptional model proposals with the SQL guard. CI exercises these boundaries before deployment.',
      finding: '783 ms',
      unit: '95th percentile latency with one client',
      result:
        'The warm HTTPS benchmark recorded no errors across 200 paced requests. Five prompts were tested with one and two clients. Latency includes network time.',
      limit:
        'This workload cannot establish sustained capacity or cold-start performance. Test mixed traffic and recovery under load separately.',
      demo: ['#status', 'Inspect service health'],
      source: ['src/datapilot/agent/sql_guard.py', 'SQL guard'],
      test: 'tests/test_sql_guard.py',
      report: 'docs/benchmarks/analyst-hosted.json',
    },
  };
  function project() {
    const selected = viewChoice('view', Object.keys(pathsByRole));
    const role = pathsByRole[selected];
    const architecture = [
      ['analyst', 'Question', 'FastAPI validates the request.', 'src/datapilot/analyst/api.py'],
      ['models', 'Plan', 'Rules select a typed action.', 'src/datapilot/analyst/planner.py'],
      ['database', 'Evidence', 'Read a query result or retrieve a passage.', 'src/datapilot/analyst/tools.py'],
      ['shield', 'Answer', 'Check the evidence, cite it or decline.', 'src/datapilot/analyst/engine.py'],
    ];
    return (
      heading(
        'Engineering case study',
        'About DataPilot',
        'Which orders deserve a closer look when a team can review only a fraction of them? DataPilot tests that decision with historical Brazilian marketplace orders.',
        repoButton(),
      ) +
      `
      <section class="case-architecture" id="architecture">
        <h2>From question to evidence</h2>
        <p>Follow a supported request through the public analyst. Each step opens its implementation.</p>
        <ol>${architecture
          .map(
            ([
              glyph,
              title,
              text,
              path,
            ]) => `<li><a href="https://github.com/JASHD12/datapilot/blob/main/${path}" target="_blank" rel="noopener noreferrer">
          <span class="case-icon">${icon(glyph)}</span><strong>${title} <span aria-hidden="true">↗</span></strong><span>${text}</span></a></li>`,
          )
          .join('')}</ol>
        <p class="case-summary">The public analyst reads historical Olist results. The local workbench can train models on private data. The two workspaces stay separate.</p>
      </section>
      <section class="case-section" id="contribution" tabindex="-1">
        <div class="eyebrow">My contribution</div>
        <h2>Design decisions and trade-offs</h2>
        <p>DataPilot is an independent educational project by Jashdeep Singh. AI tools assisted with implementation, evaluation fixtures, tests and documentation.</p>
        ${options(
          'view',
          'Choose an engineering perspective',
          Object.entries(pathsByRole).map(([id, path]) => [id, path.title]),
        )}
        <article class="case-role" aria-labelledby="case-question">
          <div class="case-metric"><strong>${esc(role.finding)}</strong><span>${esc(role.unit)}</span>
            <a href="https://github.com/JASHD12/datapilot/blob/main/${role.report}" target="_blank" rel="noopener noreferrer">Read the evidence ↗</a></div>
          <div class="case-detail">
            <h3 id="case-question">${esc(role.question)}</h3>
            <p>${esc(role.decision)}</p><p>${esc(role.result)}</p>
            <h4>Limit and next experiment</h4><p>${esc(role.limit)}</p>
            <div class="page-actions"><a class="button primary" href="${role.demo[0]}">${esc(role.demo[1])} →</a>
              ${studyDoc(...role.source)}${studyDoc(role.test, 'Tests')}</div>
          </div>
        </article>
      </section>
      <section class="case-footer">
        <div><h2>Run and verify</h2><p>Inspect the evaluation rules, automated checks and deployment procedure.</p>
        <div class="page-actions">${studyDoc('docs/WALKTHROUGH.md', 'Walkthrough')}${studyDoc('.github/workflows/ci.yml', 'CI checks')}${studyDoc('docs/RUNBOOK.md', 'Runbook')}</div></div>
        <div><h2>Contact</h2><p>Jashdeep Singh</p><div class="page-actions"><a class="button" href="mailto:jashdeep188@gmail.com">Email</a><a class="button" href="https://huggingface.co/Jash700" target="_blank" rel="noopener noreferrer">Hugging Face ↗</a></div></div>
      </section>
      <p class="source-attribution">Original data · <a href="${datasetUrl}" target="_blank" rel="noopener noreferrer">Olist Brazilian e-commerce ↗</a> · 2016–2018 · CC BY-NC-SA 4.0. Independent of Olist.</p>`
    );
  }

  let unmountAnalyst,
    loadingWorkspace = false,
    jumpToContribution = true;
  function render() {
    unmountAnalyst?.();
    unmountAnalyst = null;
    const candidate = location.hash.slice(1).split('?')[0];
    state.route = Object.hasOwn(labels, candidate) ? candidate : 'analyst';
    $('#breadcrumb-title').textContent = labels[state.route];
    document.title = `${labels[state.route]} · DataPilot`;
    document.querySelectorAll('[data-route]').forEach(link => {
      link.classList.toggle('active', link.dataset.route === state.route);
      link.setAttribute('aria-current', link.dataset.route === state.route ? 'page' : 'false');
    });
    if (['analyst', 'evaluations', 'status'].includes(state.route)) {
      $('#replay-banner').hidden = true;
      const share = parseShare(location.hash);
      if (new URLSearchParams(location.search).get('tour') === '1' && !sessionStorage.getItem('datapilot-tour-seen')) {
        sessionStorage.setItem('datapilot-tour-seen', '1');
        share.tour = true;
      }
      unmountAnalyst = mountAnalyst(main, $('#connection-indicator'), state.route, state.config, share);
      return;
    }
    if (!state.workspace && state.route !== 'project') {
      main.innerHTML = '<div class="loading-state"><span class="loader"></span><p>Opening your workspace…</p></div>';
      if (!loadingWorkspace) loadWorkspace();
      return;
    }
    if (state.workspace) markConnection();
    else showProjectConnection();
    if (state.route === 'studies') readStudyFilters();
    const renderPage = {project, explore, models, forecast, segments, reviews, knowledge, ask, studies}[state.route];
    main.innerHTML = `<div class="workbench">${renderPage()}</div>`;
    addShortcuts();
    if (state.route === 'project' && location.hash.includes('?view=') && jumpToContribution) {
      requestAnimationFrame(() => revealResult('contribution'));
    }
    jumpToContribution = false;
    document.querySelectorAll('[data-suggestion]').forEach(element =>
      element.addEventListener('click', () => {
        state.question = element.dataset.suggestion;
        $('#question').value = state.question;
        $('#question').focus();
      }),
    );
    if (state.route === 'studies' && state.studies.status === 'idle') loadStudies();
  }
  async function api(path, options = {}) {
    const response = await fetch(path, options);
    const type = response.headers.get('content-type') || '';
    if (!type.includes('application/json')) throw new Error('The Python API is unavailable at this address.');
    const payload = await response.json();
    if (!response.ok)
      throw new Error(
        typeof payload.detail === 'string'
          ? payload.detail
          : 'The request could not be completed. Check the input and try again.',
      );
    return payload;
  }
  async function post(path, data = {}) {
    return api(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
  }
  // The project page is static and needs no workspace.
  function showProjectConnection() {
    const indicator = $('#connection-indicator');
    indicator.className = 'connection replay';
    indicator.innerHTML = '<span class="status-dot"></span>Project overview';
    $('#replay-banner').hidden = true;
  }
  function markConnection() {
    const indicator = $('#connection-indicator');
    indicator.className = `connection${state.replay ? ' replay' : ''}`;
    indicator.innerHTML = `<span class="status-dot"></span>${state.replay ? (source().kind === 'public' ? 'Public Olist demo' : 'Synthetic replay') : 'Local API connected'}`;
    $('#replay-banner').hidden = !state.replay || state.route === 'project';
    if (state.replay)
      $('#replay-banner').innerHTML =
        `<span class="replay-mark" aria-hidden="true">i</span><span><strong>${source().kind === 'public' ? 'Saved Olist results' : 'Synthetic demonstration'}</strong> · Browser experiments run locally. Uploads and full training require the Python app.</span><a href="#project">How it works ↗</a>`;
  }
  function revealResult(id) {
    const element = document.getElementById(id);
    if (!element) return;
    element.focus({preventScroll: true});
    element.scrollIntoView({behavior: 'auto', block: 'start'});
  }
  function clearSampleExperiments() {
    sampleRequestId += 1;
    sampleWorker?.terminate();
    sampleWorker = null;
    state.samplePending = null;
    state.sampleResults = {};
    state.sampleErrors = {};
  }
  async function runSampleComparison(task, target) {
    if (state.samplePending) return;
    const id = ++sampleRequestId,
      workspaceHash = state.workspace.dataset_hash;
    state.samplePending = {id, task};
    state.sampleErrors[task] = null;
    render();
    let worker, timer;
    try {
      if (typeof Worker === 'undefined')
        throw new Error('This browser does not support background model training. Use a current browser.');
      if (!samplePayload) {
        const response = await fetch('./olist-training-sample.json', {cache: 'no-cache'});
        if (!response.ok) throw new Error('The training sample could not be downloaded.');
        samplePayload = await response.json();
      }
      if (id !== sampleRequestId || state.workspace.dataset_hash !== workspaceHash) return;
      const dataset = samplePayload.tasks?.[task];
      if (!dataset || dataset.target !== target)
        throw new Error('The public sample supports only its fixed delivery targets.');
      if (samplePayload.source?.archive_sha256 !== source().archive_sha256)
        throw new Error('The sample does not match this workspace source.');
      worker = new Worker(new URL('./browser-training.js?v=0.7.0-e2c1e1e5', document.baseURI));
      sampleWorker = worker;
      const result = await new Promise((resolve, reject) => {
        timer = setTimeout(() => reject(new Error('Training exceeded the 30-second demo limit.')), 30000);
        worker.onerror = () => reject(new Error('The browser training worker could not run.'));
        worker.onmessageerror = () => reject(new Error('The training result could not be read.'));
        worker.onmessage = event => {
          const message = event.data;
          if (message?.id !== id) return;
          if (message.error) reject(new Error(message.error));
          else if (message.result) resolve(message.result);
        };
        worker.postMessage({id, task, target, dataset, seed: 42});
      });
      if (id !== sampleRequestId || state.workspace.dataset_hash !== workspaceHash) return;
      result.split = dataset.split;
      result.limitations = [...(result.limitations || []), ...(dataset.limitations || [])];
      result.provenance = {
        execution: 'Live training in a browser Web Worker',
        source: samplePayload.source,
        sample_sha256: dataset.sample_sha256,
        seed: 42,
        recorded_at: new Date().toISOString(),
      };
      state.sampleResults[task] = result;
      toast('Sample comparison complete. The full-data benchmark is unchanged.');
    } catch (error) {
      if (id === sampleRequestId) state.sampleErrors[task] = error.message;
    } finally {
      clearTimeout(timer);
      worker?.terminate();
      if (id === sampleRequestId) {
        sampleWorker = null;
        state.samplePending = null;
        if (state.route === 'models') {
          render();
          if (state.sampleResults[task]) revealResult('sample-' + task);
        }
      }
    }
  }
  async function mutate(operation, message) {
    if (state.replay) return toast('This is a saved replay. Run DataPilot locally to upload data or train models.');
    if (state.busy) return;
    state.busy = true;
    document.querySelectorAll('button').forEach(button => (button.disabled = true));
    toast('Working locally. The result will appear when the operation completes.');
    try {
      await operation();
      clearSampleExperiments();
      state.workspace = await api('/api/workspace');
      state.answer = null;
      render();
      toast(message);
    } catch (error) {
      toast(error.message, true);
      render();
    } finally {
      state.busy = false;
    }
  }
  document.addEventListener('click', event => {
    const example = event.target.closest('[data-example-input]');
    if (example) {
      const field = document.getElementById(example.dataset.exampleInput);
      field.value = example.dataset.query;
      field.form.requestSubmit();
      return;
    }
    const choice = event.target.closest('[data-choice]');
    if (choice) {
      setView(choice.dataset.choice, choice.dataset.value);
      $('[data-choice][aria-pressed=true]', main)?.focus({preventScroll: true});
      return;
    }
    const target = event.target.closest('[data-action]');
    if (!target) return;
    const action = target.dataset.action;
    if (action === 'study-tab') {
      const next = ['review', 'retrieval', 'generation'].includes(target.dataset.tab) ? target.dataset.tab : 'review';
      if (next !== 'generation' && (state.generation.pending || state.generation.status === 'loading'))
        cancelGeneration(false);
      state.studyTab = next;
      setView();
      document.querySelector(`[data-action="study-tab"][data-tab="${state.studyTab}"]`)?.focus();
      return;
    }
    if (action === 'reload-studies') {
      state.studies.status = 'idle';
      render();
      return;
    }
    if (action === 'download-study-markdown' || action === 'download-study-json') {
      downloadStudy(
        ['review', 'retrieval', 'generation'].includes(target.dataset.study) ? target.dataset.study : 'review',
        action.endsWith('json') ? 'json' : 'markdown',
      );
      return;
    }
    if (action === 'load-generation') {
      loadGeneration();
      return;
    }
    if (action === 'cancel-generation') {
      cancelGeneration();
      return;
    }
    if (action === 'reveal-generation') {
      revealResult('generation-live-panel');
      return;
    }
    if (action === 'download-live-generation') {
      downloadLiveGeneration();
      return;
    }
    if (action === 'generation-example') {
      if (state.generation.pending || state.generation.status === 'loading') return;
      state.generation = {
        ...state.generation,
        query:
          target.dataset.example === 'unsupported'
            ? "What is Olist's current refund policy?"
            : 'What does mean absolute error measure?',
        result: null,
        retrieval: null,
      };
      render();
      $('#generation-query')?.focus();
      return;
    }
    if (action === 'load-semantic') {
      loadSemantic();
      return;
    }
    if (action === 'reveal-semantic') {
      revealResult('semantic-search-panel');
      return;
    }
    if (action === 'cancel-semantic') {
      cancelSemantic();
      return;
    }
    if (action === 'upload-dataset' || action === 'upload-knowledge') {
      if (state.replay) return toast('Uploads run in the local Python application. See the project README for setup.');
      $(action === 'upload-dataset' ? '#dataset-file' : '#knowledge-file').click();
    }
    if (action === 'load-olist') {
      loadOlist();
      return;
    }
    if (action === 'view-comparison') {
      revealResult('recorded-' + target.dataset.task);
      return;
    }
    if (action === 'view-forecast') {
      revealResult('recorded-forecast');
      return;
    }
    if (action === 'view-segments') {
      revealResult('recorded-segments');
      return;
    }
    if (action === 'combined-report') {
      state.answer = browserAnswer('Generate combined report');
      state.question = 'Generate combined report';
      render();
      revealResult('report-result');
      return;
    }
    if (action === 'download-report') {
      downloadReport();
      return;
    }
    if (action === 'reset-demo') mutate(() => post('/api/datasets/demo'), 'Synthetic demonstration loaded.');
    if (action === 'run-segments') mutate(() => post('/api/segments'), 'Profile analysis completed.');
    if (action === 'export-results') {
      const blob = new Blob(
        [
          JSON.stringify(
            {
              source: source(),
              dataset_hash: state.workspace.dataset_hash,
              recorded_full_data_results: results(),
              live_browser_sample_results: state.sampleResults,
            },
            null,
            2,
          ),
        ],
        {type: 'application/json'},
      );
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = 'datapilot-results.json';
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }
  });
  document.addEventListener('submit', async event => {
    const form = event.target.closest('[data-form]');
    if (!form) return;
    event.preventDefault();
    const kind = form.dataset.form,
      data = Object.fromEntries(new FormData(form));
    if (kind === 'grounded-generation') return runGeneration(data);
    if (kind === 'semantic-search') return runSemanticSearch(data);
    if (kind === 'predict-order') {
      predictOrder(data);
      render();
      return;
    }
    if (kind === 'review-search') {
      state.reviewSearch = data.query;
      render();
      $('#review-search')?.focus({preventScroll: true});
      $('.example-search', main)?.scrollIntoView({block: 'center'});
      return;
    }
    if (kind.startsWith('train-')) {
      const task = kind.slice(6);
      if (state.replay && source().kind === 'public') return runSampleComparison(task, data.target);
      return mutate(() => post('/api/models/train', {task, target: data.target}), 'Model comparison completed.');
    }
    if (kind === 'forecast') return mutate(() => post('/api/forecast', data), 'Forecast completed.');
    if (kind === 'search') {
      state.searchQuery = data.query;
      state.searchDone = true;
      try {
        if (state.replay) {
          state.search = rankedSearch(data.query);
        } else state.search = (await post('/api/knowledge/search', {query: data.query})).results || [];
        render();
        if (state.route === 'knowledge') $('#document-search')?.focus({preventScroll: true});
      } catch (error) {
        toast(error.message, true);
      }
      return;
    }
    if (kind === 'ask') {
      state.question = data.question;
      const submit = $('button[type="submit"],button:not([type])', form);
      if (submit) submit.disabled = true;
      try {
        if (state.replay) {
          state.answer = browserAnswer(data.question);
        } else state.answer = await post('/api/assistant', {question: data.question});
        render();
        revealResult('report-result');
      } catch (error) {
        toast(error.message, true);
        if (submit) submit.disabled = false;
      }
    }
  });
  document.addEventListener('change', event => {
    const target = event.target.closest('[data-study-control]');
    if (!target) return;
    const key = target.dataset.studyControl;
    if (
      ![
        'studyCohort',
        'studyQuestionSplit',
        'studyQuestionLanguage',
        'studyQuestionKind',
        'studyCaseId',
        'studyRetrievalMethod',
        'studyGenerationSplit',
        'studyGenerationCaseId',
        'studyGenerationMethod',
      ].includes(key)
    )
      return;
    state[key] = target.value;
    if (['studyQuestionSplit', 'studyQuestionLanguage', 'studyQuestionKind'].includes(key)) state.studyCaseId = '';
    if (key === 'studyGenerationSplit') state.studyGenerationCaseId = '';
    const id = target.id;
    setView();
    document.getElementById(id)?.focus({preventScroll: true});
  });
  for (const [id, path, label] of [
    ['dataset-file', '/api/datasets/upload', 'Dataset uploaded.'],
    ['knowledge-file', '/api/knowledge/upload', 'Document added.'],
  ])
    $(`#${id}`).addEventListener('change', event => {
      const file = event.target.files[0];
      if (!file) return;
      const body = new FormData();
      body.append('file', file);
      mutate(() => api(path, {method: 'POST', body}), label);
      event.target.value = '';
    });
  document.addEventListener('input', event => {
    if (event.target.id === 'generation-query' && !state.generation.pending && state.generation.status !== 'loading')
      state.generation.query = event.target.value;
  });
  window.addEventListener('hashchange', () => {
    jumpToContribution = true;
    if (
      location.hash.split('?')[0] !== '#studies' &&
      (state.generation.pending || state.generation.status === 'loading')
    )
      cancelGeneration(false);
    render();
    main.focus({preventScroll: true});
    window.scrollTo({top: 0, behavior: 'auto'});
  });
  async function initialize() {
    try {
      const configResponse = await fetch('./site-config.json');
      if (configResponse.ok) state.config = await configResponse.json();
    } catch {}
    render();
  }

  // The analyst reads public artifacts only. Load the local user's separate
  // workbench lazily, without blocking the analyst or requesting private data.
  async function loadWorkspace() {
    loadingWorkspace = true;
    // Only the local app has this route. Its /site-config.json says so.
    try {
      if (!state.config.workspace_api) throw new Error('No workspace API');
      state.workspace = await api('/api/workspace');
      state.apiWorkspace = state.workspace;
    } catch {
      try {
        let snapshot = await fetch('./olist-snapshot.json');
        if (!snapshot.ok) snapshot = await fetch('./demo-snapshot.json');
        if (!snapshot.ok) throw new Error('Snapshot not found');
        state.workspace = await snapshot.json();
        state.replay = true;
      } catch {
        loadingWorkspace = false;
        if (unmountAnalyst) return;
        $('#connection-indicator').className = 'connection offline';
        $('#connection-indicator').textContent = 'Not connected';
        main.innerHTML =
          '<div class="error-page"><div class="eyebrow">WORKSPACE UNAVAILABLE</div><h1>Start the local application.</h1><p>The Python API and saved demonstration are unavailable at this address. From the project directory, install the dependencies and run <code>datapilot serve</code>.</p><p>To prepare a demonstration, run <code>python scripts/build_olist_demo.py --help</code>.</p><button class="button primary" data-action="reload">Try again</button></div>';
        main.querySelector('[data-action=reload]').addEventListener('click', () => location.reload());
        return;
      }
    }
    loadingWorkspace = false;
    if (!unmountAnalyst) render();
  }
  initialize();
})();
