/** Workbench pages: document library, evidence reports and customer reviews. */
import {post} from './api-client.js?v=0.10.0-5c61732c';
import {bars, modelTable, studyConfusion} from './charts.js?v=0.10.0-5c61732c';
import {browserAnswer, downloadReport, rankedSearch, reviewAnalysis} from './evidence-report.js?v=0.10.0-5c61732c';
import {attribution, main, render, source, state, strip} from './state.js?v=0.10.0-5c61732c';
import {
  $,
  $$,
  button,
  details,
  empty,
  esc,
  heading,
  icon,
  limits,
  metric,
  note,
  number,
  panel,
  revealResult,
  toast,
} from './ui.js?v=0.10.0-5c61732c';

function documentCards(documents) {
  if (!documents.length)
    return empty(
      'No documents listed',
      state.replay
        ? 'Try a keyword search to check for indexed excerpts in this workspace.'
        : 'Use Add document to index a file for search.',
    );
  return `<div class="document-list">${documents
    .map(
      doc =>
        `<article class="document"><div class="doc-icon">${icon('knowledge')}</div><div><h3>${esc(doc.title || doc.filename)}</h3><p>${esc(
          doc.description || doc.source || 'Local document',
        )}</p><div class="document-meta"><span>${esc(
          doc.filename || doc.id,
        )}</span><span>·</span><span>${number(doc.chunks)} passages</span></div>${
          doc.excerpts ? details('Preview source text', doc.excerpts) : ''
        }</div></article>`,
    )
    .join('')}</div>`;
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
    `<form data-form="search" class="knowledge-search"><label class="sr-only" for="document-search">Search
      documents</label><input class="search-input" id="document-search" name="query"
  placeholder="Search for validation, source data, policy…" value="${esc(state.searchQuery || '')}" required
  minlength="2"><button class="button primary">Search documents</button></form>` +
    queryExamples('document-search', [
      ['Delivery problems', 'delivery'],
      ['Validation', 'validation'],
      ['Forecasting', 'forecast'],
    ]) +
    (state.searchDone
      ? `<div class="section-heading"><h2>Retrieved passages</h2><p>${state.search.length} matches · ${
          state.replay ? 'ranked lexical matches' : 'TF-IDF lexical similarity'
        }</p></div><div class="search-results">${
          state.search.length
            ? state.search
                .map(
                  hit =>
                    `<article class="search-result"><h3>${esc(hit.title)}</h3><p>${esc(hit.text)}</p><div
                      class="search-result-meta">${esc(hit.section || '')} · ${esc(hit.source)}${
                        hit.score !== undefined ? ` · score ${number(hit.score, 3)}` : ''
                      }</div></article>`,
                )
                .join('')
            : empty(
                'No supporting passage found',
                'Try a more specific term or add a document that contains the information.',
              )
        }</div>`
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
  return `<div class="answer" id="report-result" tabindex="-1"><h2>Evidence report</h2><div class="answer-title"><span
    class="status-dot"></span>${
      response.mode === 'optional_llm' ? 'OPTIONAL MODEL SYNTHESIS' : 'EVIDENCE REPORT · NO LLM GENERATION'
    }</div><div class="answer-content">${esc(response.answer || 'No answer was returned.')}</div>${
      sources.length
        ? `<div class="evidence-list">${sources
            .map(
              (item, i) =>
                `<div class="evidence-item"><strong>[${i + 1}] ${esc(
                  item.title || item.source || item.id,
                )}</strong><br>${esc(item.section || '')} · ${
                  item.url && /^https?:\/\//.test(item.url)
                    ? `<a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">${esc(item.source || item.id)} ↗</a>`
                    : esc(item.source || item.id)
                }</div>`,
            )
            .join('')}</div>`
        : ''
    }${
      calls.length
        ? `<h3>How this report was built</h3><ol class="report-steps">${calls
            .map(call => `<li>${esc(String(call.name || call.tool || 'Read evidence').replaceAll('_', ' '))}</li>`)
            .join('')}</ol>`
        : ''
    }${details(
      'Numerical and retrieval evidence',
      response.evidence || [],
    )}${details('Tool trace', calls)}${details('Workflow', response.workflow || {})}${limits(response.limitations)}</div>`;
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
    `<div class="ask-layout"><section class="panel"><form class="ask-form" data-form="ask"><label class="code-label"
      for="question">YOUR QUESTION</label><textarea id="question" name="question" maxlength="2000" minlength="2" required
  placeholder="What do the recorded model results show?">${esc(state.question || '')}</textarea><div class="ask-form-footer"><p>${
    state.replay
      ? 'Your browser builds the report from saved results. No API key required.'
      : 'No API key required. Model generation is optional and off by default.'
  }</p><button class="button primary">Inspect evidence <span aria-hidden="true">↗</span></button></div><div
      class="suggestions">${suggestions
        .map(
          question =>
            `<button type="button" class="suggestion" data-suggestion="${esc(question)}">${esc(question)}<span
            aria-hidden="true">↗</span></button>`,
        )
        .join('')}</div></form>${answerMarkup(state.answer)}</section><aside>${panel(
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
      )}${note(
        'Check the cited sources and limitations before drawing conclusions. Model associations cannot establish causality.',
      )}</aside></div>`
  );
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
      'Compare rating predictions and recurring complaints in Portuguese reviews. The labels come from star ratings, ' +
        'which only approximate sentiment.',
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
  html += `<div class="metrics">${metric(
    'Text reviews',
    number(a.labeled_rows ?? a.rows),
    'Nonempty reviews in this experiment',
    'knowledge',
  )}${metric(
    'Rating groups',
    number(a.labels?.length || 3),
    'Negative 1–2 / neutral 3 / positive 4–5',
    'segments',
  )}${metric(
    'Training reviews',
    number(a.train_rows ?? a.split?.train_rows),
    'Earlier review period',
    'models',
  )}${metric('Holdout reviews', number(a.test_rows ?? a.split?.test_rows), 'Later review period', 'shield')}</div>`;
  const labelMetric = a.models.find(item => item.metrics?.macro_f1 !== undefined && /tf-idf/i.test(item.name));
  const finding = labelMetric
    ? `<p class="finding"><strong>${number(labelMetric.metrics.macro_f1, 4)} macro-F1</strong> The text model gives each
      rating group equal weight in this score. Compare the stricter split with repeated wording removed in <a
  href="#studies?cohort=novel_text_test">Studies →</a></p>`
    : '';
  html += `<div class="grid-equal">${panel(
    'Rating-group model comparison',
    'Vocabulary and model fit earlier reviews only.',
    finding + modelTable(a),
    'HELD-OUT METRICS',
  )}${panel(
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
  html += `<form data-form="review-search" class="knowledge-search"><label class="sr-only" for="review-search">Search
    review excerpts</label><input class="search-input" id="review-search" name="query"
  placeholder="Search entrega, atraso, qualidade…" value="${esc(state.reviewSearch)}"><button
  class="button primary">Search excerpts</button></form>`;
  html += queryExamples('review-search', [
    ['Delivery', 'entrega'],
    ['Delay', 'atraso'],
    ['Quality', 'qualidade'],
  ]);
  const query = state.reviewSearch.trim();
  let chunks = query ? rankedSearch(query, reviewChunks()) : reviewChunks().slice(0, 6);
  if (!chunks.length && !query)
    chunks = (a.examples || []).slice(0, 6).map((row, i) => ({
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

function searchMarkup(chunks) {
  if (!chunks?.length)
    return empty(
      'No supporting excerpt found',
      'Try a Portuguese source term such as entrega or a more specific method question.',
    );
  return `<div class="search-results">${chunks
    .map(
      (hit, i) =>
        `<article class="search-result"><h3>[${i + 1}] ${esc(
          hit.title || 'Source excerpt',
        )}</h3><p>${esc(hit.text)}</p><div class="search-result-meta">${esc(hit.section || '')} · ${esc(hit.source || '')} ${
          hit.score !== undefined ? `· lexical score ${number(hit.score, 3)}` : ''
        }</div></article>`,
    )
    .join('')}</div>`;
}

async function search({query}) {
  state.searchQuery = query;
  state.searchDone = true;
  try {
    state.search = state.replay ? rankedSearch(query) : (await post('/api/knowledge/search', {query})).results || [];
    render();
    if (state.route === 'knowledge') $('#document-search')?.focus({preventScroll: true});
  } catch (error) {
    toast(error.message, true);
  }
}

async function answer({question}, form) {
  state.question = question;
  const submit = $('button[type="submit"],button:not([type])', form);
  if (submit) submit.disabled = true;
  try {
    state.answer = state.replay ? browserAnswer(question) : await post('/api/assistant', {question});
    render();
    revealResult('report-result');
  } catch (error) {
    toast(error.message, true);
    if (submit) submit.disabled = false;
  }
}

export const views = {knowledge, ask, reviews};
export const actions = {
  'combined-report': () => {
    state.question = 'Generate combined report';
    state.answer = browserAnswer(state.question);
    render();
    revealResult('report-result');
  },
  'download-report': downloadReport,
};
export const forms = {
  search,
  ask: answer,
  'review-search': data => {
    state.reviewSearch = data.query;
    render();
    $('#review-search')?.focus({preventScroll: true});
    $('.example-search', main)?.scrollIntoView({block: 'center'});
  },
};

/** Suggested questions fill the field and wait for the visitor to send them. */
export function opened() {
  $$('[data-suggestion]').forEach(element =>
    element.addEventListener('click', () => {
      state.question = element.dataset.suggestion;
      $('#question').value = state.question;
      $('#question').focus();
    }),
  );
}
