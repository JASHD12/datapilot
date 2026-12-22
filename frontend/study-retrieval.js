/** Research study: retrieval, with semantic search in the browser. */
import {render, state} from './state.js?v=0.10.0-5ea342dd';
import {semanticProgress, studyLoading, studyMetric, studyNotice} from './study-parts.js?v=0.10.0-5ea342dd';
import {
  $,
  button,
  details,
  empty,
  esc,
  limits,
  metric,
  number,
  panel,
  revealResult,
  studyDoc,
  table,
  toast,
} from './ui.js?v=0.10.0-5ea342dd';

let semanticClient = null;

let semanticRequestId = 0;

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
      return `<article class="search-result"><div class="study-hit-heading"><h3>${index + 1}. ${esc(
        hit.title || hit.id || 'Source passage',
      )}</h3>${
        caseItem
          ? `<span class="tag ${relevant ? '' : 'neutral'}">${relevant ? 'SEED RELEVANT' : 'NOT LABELED RELEVANT'}</span>`
          : ''
      }</div><p>${esc(
        hit.text || 'Passage text is unavailable in this artifact.',
      )}</p><div class="search-result-meta">${esc(hit.source || '')} · ${esc(hit.section || hit.id || '')} · ranking
        score ${studyMetric(hit.score)}${
          hit.source_url && /^https?:\/\//.test(hit.source_url)
            ? ` · <a href="${esc(hit.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>`
            : ''
        }</div></article>`;
    })
    .join('')}</div>`;
}

export function retrievalMetrics(method, split) {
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
    `<p class="study-caption">${esc(
      data.model?.download_notice ||
        'Optional first use downloads an open model of roughly 120 MB from Hugging Face. Encoding runs on your device; ' +
          'there is no paid model API. A slower connection or limited browser memory may prevent loading.',
    )}</p><div class="study-actions">${button(
      'load-semantic',
      live.status === 'ready' ? 'Reload local model' : loading ? 'Loading model…' : 'Load semantic model',
      true,
      busy ? 'disabled' : '',
    )}${
      busy ? button('cancel-semantic', 'Cancel') : ''
    }</div><p class="semantic-status" id="semantic-status" role="status">${esc(status)}</p>${
      live.error
        ? `<p class="sample-error" role="alert">${esc(live.error)} You can retry loading. The recorded comparison and
          lexical workbench remain available.</p>`
        : ''
    }<form data-form="semantic-search" class="semantic-form"><div class="field"><label for="semantic-query">YOUR QUERY ·
      ENGLISH OR PORTUGUESE</label><input id="semantic-query" name="query" maxlength="500" minlength="2" required
  value="${esc(live.query)}" placeholder="How do the models avoid using future information?"></div><div
  class="semantic-form-bottom"><div class="field"><label for="semantic-method">RETRIEVAL METHOD</label><select
  id="semantic-method" name="mode"><option value="hybrid" ${live.mode === 'hybrid' ? 'selected' : ''}>Hybrid: lexical +
  dense (experimental)</option><option value="dense" ${live.mode === 'dense' ? 'selected' : ''}>Dense
  embeddings</option></select></div><button class="button primary" ${
    live.status !== 'ready' || busy ? 'disabled' : ''
  }>Search passages</button></div></form>${
    live.modelInfo
      ? details('Browser encoder verification', {
          passages: live.modelInfo.corpusSize,
          minimum_reference_cosine: live.modelInfo.probeCosine,
          probe_checks: live.modelInfo.probeResults,
          vector_source: live.modelInfo.vectorSource,
          threshold_source: live.modelInfo.thresholdSource,
          development_thresholds: live.modelInfo.thresholds,
          interpretation:
            'Three public tokenization/embedding checks verify compatibility. Live corpus and query vectors share ' +
            'this browser runtime; saved native-CPU scores may differ. This is not a retrieval-quality guarantee.',
        })
      : ''
  }${
    output
      ? `<div class="semantic-result" id="semantic-result" tabindex="-1"><div class="eyebrow">LIVE BROWSER RETRIEVAL</div><h3>${
          output.abstained ? 'Insufficient support at the development threshold' : 'Ranked source passages'
        }</h3><p class="study-caption">${esc(output.method || live.mode)} · ${number(output.elapsed_ms / 1000, 2)} seconds. ${
          output.abstained
            ? 'The query was rejected at the development-selected threshold; no passage is presented as supporting evidence.'
            : 'Scores rank passages; they are not probabilities of truth.'
        } No answer generation is performed.</p>${retrievalHitMarkup(output.hits, data)}${details(
          'Retrieval decision',
          {
            method: output.method,
            abstained: output.abstained,
            threshold: output.threshold,
            top_score: output.top_score,
            scope: output.scope,
          },
        )}</div>`
      : ''
  }`,
    'OPT-IN / ON YOUR DEVICE',
  );
}

export function retrievalStudy() {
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
    `<div class="study-intro"><div><div class="eyebrow">02 / MULTILINGUAL RETRIEVAL</div><h2>${esc(
      data.title || 'Which retrieval method finds the supporting passage?',
    )}</h2><p>${esc(
      data.scope ||
        'Compare a lexical baseline, multilingual dense embeddings and hybrid retrieval on the same versioned corpus.',
    )}</p></div><span class="tag">RECORDED EXPERIMENT</span></div>` +
    studyNotice(
      'Seed relevance judgments, open to review',
      data.benchmark?.annotation_status ||
        'These questions and passage judgments were authored with AI assistance. They have not been independently ' +
          'validated by a human reviewer.',
    ) +
    `<div class="study-actions">${button(
      'reveal-semantic',
      'Try browser semantic search',
      true,
    )}<span class="study-caption">Optional model download; saved results below need no model.</span></div>` +
    `<div class="study-metrics">${metric(
      'Indexed passages',
      number(typeof data.corpus?.chunks === 'number' ? data.corpus.chunks : data.passages?.length),
      'Same corpus for every method',
      'knowledge',
    )}${metric(
      'Development questions',
      number(data.benchmark?.dev_questions),
      'Threshold selection uses this split',
      'models',
    )}${metric(
      'Test questions',
      number(data.benchmark?.test_questions),
      'Reported separately from development',
      'shield',
    )}${metric('Embedding dimensions', number(model.dimensions), 'Multilingual query and passage vectors', 'studies')}</div>` +
    panel(
      'Compare on the same questions',
      'Ranking quality is measured on answerable questions. Abstention is evaluated separately.',
      `<div class="study-controls"><div class="field"><label for="study-question-split">QUESTION SPLIT</label><select
        id="study-question-split" data-study-control="studyQuestionSplit"><option value="test" ${
          state.studyQuestionSplit === 'test' ? 'selected' : ''
        }>Test questions</option><option value="dev" ${
          state.studyQuestionSplit === 'dev' ? 'selected' : ''
        }>Development questions</option></select></div></div>${table(metrics, [
          'method',
          'recall_at_3',
          'MRR_at_3',
          'nDCG_at_3',
          'unanswerable_abstention',
          'answerable_coverage',
        ])}<p class="study-caption">${number(splitCount)} questions in the selected split. Method thresholds are chosen on
        development questions only. A better ranking score does not establish that a generated answer is correct.</p><dl
  class="study-definitions"><div><dt>Recall@3</dt><dd>Fraction of labeled relevant passages found in the first three
  results.</dd></div><div><dt>MRR@3</dt><dd>Reciprocal rank of the first relevant passage, averaged across
  queries.</dd></div><div><dt>nDCG@3</dt><dd>Ranking quality that rewards placing relevant passages near the
  top.</dd></div><div><dt>Abstention / coverage</dt><dd>Rejection of unanswerable questions / acceptance of answerable
  questions.</dd></div></dl>`,
      'LEXICAL / DENSE / HYBRID',
    ) +
    panel(
      'Inspect a benchmark question',
      'Switch methods to see the actual ranked passages and seed relevance labels.',
      `<div class="study-controls"><div class="field"><label for="study-question-language">LANGUAGE</label><select
        id="study-question-language" data-study-control="studyQuestionLanguage"><option value="all" ${
          state.studyQuestionLanguage === 'all' ? 'selected' : ''
        }>All languages</option>${languages
          .map(
            language =>
              `<option value="${esc(language)}" ${state.studyQuestionLanguage === language ? 'selected' : ''}>${esc(language)}</option>`,
          )
          .join('')}</select></div><div class="field"><label for="study-question-kind">QUESTION TYPE</label><select
          id="study-question-kind" data-study-control="studyQuestionKind"><option value="all" ${
            state.studyQuestionKind === 'all' ? 'selected' : ''
          }>All questions</option><option value="answerable" ${
            state.studyQuestionKind === 'answerable' ? 'selected' : ''
          }>Answerable</option><option value="unanswerable" ${
            state.studyQuestionKind === 'unanswerable' ? 'selected' : ''
          }>Unanswerable</option></select></div><div class="field"><label for="study-retrieval-method">METHOD</label><select
        id="study-retrieval-method" data-study-control="studyRetrievalMethod">${(data.methods || [])
          .map(
            item =>
              `<option value="${esc(item.id)}" ${method?.id === item.id ? 'selected' : ''}>${esc(item.label || item.id)}</option>`,
          )
          .join('')}</select></div></div>${
          cases.length
            ? `<div class="field study-question-field"><label for="study-case">BENCHMARK QUESTION</label><select
            id="study-case" data-study-control="studyCaseId">${cases
              .map(
                item =>
                  `<option value="${esc(item.id)}" ${selected?.id === item.id ? 'selected' : ''}>${esc(item.query)}</option>`,
              )
              .join(
                '',
              )}</select></div><div class="study-question"><span class="tag ${selected.answerable ? '' : 'amber'}">${
              selected.answerable ? 'ANSWERABLE SEED QUESTION' : 'UNANSWERABLE SEED QUESTION'
            }</span><h3>${esc(selected.query)}</h3><p>${esc(selected.language)} · ${esc(selected.split)} ·
              ${number(selected.relevant_ids?.length)} labeled relevant passages</p></div>${
                result
                  ? `<p class="study-caption"><strong>Recorded decision: ${result.abstained ? 'abstained' : 'accepted'}.</strong> ${
                      selected.answerable
                        ? result.abstained
                          ? 'An answerable seed question was rejected.'
                          : 'Read the ranked passages to check whether evidence was found.'
                        : result.abstained
                          ? 'The method rejected this unanswerable seed question.'
                          : 'The method accepted a question labeled unanswerable: a seed false positive.'
                    } ${esc(selected.judgment_note || '')}</p>`
                  : ''
              }${retrievalHitMarkup(hits, data, selected)}${details('Recorded query decision', result)}`
            : empty('No questions match these filters', 'Choose another language or question type.')
        }`,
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
    `<div class="study-actions">${button(
      'download-study-markdown',
      'Download study report',
      true,
      'data-study="retrieval"',
    )}${button(
      'download-study-json',
      'Download results JSON',
      false,
      'data-study="retrieval"',
    )}${studyDoc('docs/RETRIEVAL_STUDY.md', 'Reproduce the experiment')}</div>`
  );
}

function updateSemanticProgress(value, requestId) {
  if (requestId !== semanticRequestId) return;
  state.semantic.progress = semanticProgress(value);
  const status = $('#semantic-status');
  if (status) status.textContent = state.semantic.progress;
}

export async function loadSemantic() {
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
      new URL('./retrieval-study.json?v=0.10.0-5ea342dd', document.baseURI).href,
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

export function cancelSemantic() {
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

export async function runSemanticSearch(data) {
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
