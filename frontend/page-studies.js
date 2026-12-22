/** Research studies: tabs, the review study and downloads. */
import {downloadStudy} from './study-exports.js?v=0.10.0-5c61732c';
import {
  busy,
  cancelGeneration,
  downloadLiveGeneration,
  loadGeneration,
  runGeneration,
  showExample,
} from './generation-live.js?v=0.10.0-5c61732c';
import {setView} from './views.js?v=0.10.0-5c61732c';
import {studyConfusion} from './charts.js?v=0.10.0-5c61732c';
import {render, state} from './state.js?v=0.10.0-5c61732c';
import {generationStudy} from './study-generation.js?v=0.10.0-5c61732c';
import {studyLoading, studyMetric, studyNotice} from './study-parts.js?v=0.10.0-5c61732c';
import {cancelSemantic, loadSemantic, retrievalStudy, runSemanticSearch} from './study-retrieval.js?v=0.10.0-5c61732c';
import {
  $,
  button,
  details,
  esc,
  heading,
  limits,
  metric,
  number,
  panel,
  percent,
  revealResult,
  studyDoc,
  table,
  nearest,
} from './ui.js?v=0.10.0-5c61732c';

async function loadStudies() {
  if (state.studies.status === 'loading') return;
  state.studies.status = 'loading';
  state.studies.errors = {};
  const kinds = ['review', 'retrieval', 'generation'];
  const outcomes = await Promise.allSettled(
    kinds.map(async kind => {
      const response = await fetch(`./${kind}-study.json?v=0.10.0-5c61732c`);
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
    `<div class="study-intro"><div><div class="eyebrow">01 / TEXT CLASSIFICATION</div><h2>${esc(
      data.title || 'Does the model generalize beyond familiar wording?',
    )}</h2><p>${esc(
      data.question ||
        'Audit rating-group classification on later reviews and on previously unseen normalized wording.',
    )}</p></div><span class="tag">RECORDED EXPERIMENT</span></div>` +
    studyNotice(
      'Retrospective study',
      'The Olist data and earlier holdout results were already inspected. Candidate selection uses the validation ' +
        'period only; this later test is a retrospective diagnostic, not pristine unseen research evidence.',
    ) +
    panel(
      'Choose the evaluation cohort',
      'The same selected model is evaluated on both cohorts.',
      `<div class="study-controls"><div class="field"><label for="study-review-cohort">TEST COHORT</label><select
        id="study-review-cohort" data-study-control="studyCohort"><option value="test"
  ${cohort === 'test' ? 'selected' : ''}>All later test reviews</option><option value="novel_text_test" ${
    cohort === 'novel_text_test' ? 'selected' : ''
  }>Wording unseen in train and validation</option></select></div></div><p class="study-caption">${
    cohort === 'test'
      ? 'Includes repeated wording, as found in the recorded dataset.'
      : 'Excludes test reviews whose normalized wording appeared in either earlier period. This is a subset ' +
        'diagnostic, not a new dataset.'
  }</p>`,
      'SAME MODEL / TWO COHORTS',
    ) +
    `<div class="study-metrics">${metric(
      'Macro F1',
      studyMetric(metrics.macro_f1),
      'Equal weight for all three rating groups',
      'reviews',
    )}${metric(
      'Majority macro F1',
      studyMetric(baseline.macro_f1),
      'Constant-class reference on this cohort',
      'models',
    )}${metric(
      'Evaluation reviews',
      number(evaluation?.rows),
      'Rows in the selected later cohort',
      'database',
    )}${metric('Accuracy', percent(metrics.accuracy), 'Read together with minority-class scores', 'shield')}</div>` +
    `<div class="grid-equal">${panel(
      'Which groups does it miss?',
      'Per-class results expose errors hidden by overall accuracy.',
      table(perClass, ['rating_group', 'precision', 'recall', 'F1', 'reviews']),
      'CLASS-LEVEL ERRORS',
    )}${panel(
      'Where do mistakes go?',
      'Inspect actual and predicted rating groups.',
      studyConfusion(evaluation?.confusion_matrix, data.labels || ['negative', 'neutral', 'positive']),
      'CONFUSION MATRIX',
    )}</div>` +
    (interval
      ? studyNotice(
          'Uncertainty from resampling review wording',
          `${number(
            (interval.confidence ?? 0.95) * 100,
          )}% bootstrap interval for macro F1: ${studyMetric(interval.lower)}–${studyMetric(interval.upper)}. Resampling unit: ${
            interval.unit || 'normalized text groups'
          }; ${number(interval.replicates)} replicates. ${
            difference?.available !== false && Number.isFinite(difference?.lower) && Number.isFinite(difference?.upper)
              ? ` Paired macro-F1 difference versus the majority baseline: ${studyMetric(
                  difference.lower,
                )}–${studyMetric(difference.upper)}.`
              : ''
          } This interval does not establish performance on another marketplace.`,
        )
      : '') +
    `<div class="grid-equal space-top">${panel(
      'Model choice happens before the test',
      'Predeclared feature representations compete on validation reviews.',
      table(rows, ['candidate', 'selected', 'validation_macro_F1', 'validation_accuracy']),
      'VALIDATION ONLY',
    )}${panel(
      'Repeated wording audit',
      'Counts describe overlap across the chronological boundary.',
      `<dl class="study-stat-list"><div><dt>Test reviews seen in earlier periods</dt><dd>${number(
        data.duplicates?.test_seen_before_rows,
      )} <small>(${percent(
        data.duplicates?.test_seen_before_fraction,
      )})</small></dd></div><div><dt>Validation reviews seen in training</dt><dd>${number(
        data.duplicates?.validation_seen_train_rows,
      )}</dd></div><div><dt>Repeated rows within the test period</dt><dd>${number(
        data.duplicates?.within_test_repeated_rows,
      )}</dd></div></dl><p class="study-caption">${esc(
        data.duplicates?.normalization ||
          data.protocol?.normalization ||
          'Read the experiment protocol for normalization rules.',
      )}</p>`,
      'OVERLAP AUDIT',
    )}</div>` +
    panel(
      'Chronological experiment design',
      'Vocabulary is fitted on training reviews; validation selects a candidate; test scores are reported afterward.',
      splitTable,
      'THREE TIME PERIODS',
    ) +
    panel(
      'What the experiment tells us',
      'Read the observed results alongside their scope.',
      `<ul class="study-findings">${(data.findings || [])
        .map(finding => `<li>${esc(finding)}</li>`)
        .join(
          '',
        )}</ul><p class="study-caption">Selected model: <strong>${esc(data.selected_model?.name || 'Unavailable')}</strong>. ${esc(
        data.selected_model?.selection_reason || data.protocol?.selection_rule || '',
      )}</p>`,
      'FAILURES INCLUDED',
    ) +
    details('Model definitions and reproducibility', {
      source: data.source,
      protocol: data.protocol,
      candidates: data.candidates?.map(({validation, ...model}) => model),
      normalization: data.duplicates?.normalization,
    }) +
    limits(data.limitations) +
    `<div class="study-actions">${button(
      'download-study-markdown',
      'Download study report',
      true,
      'data-study="review"',
    )}${button(
      'download-study-json',
      'Download results JSON',
      false,
      'data-study="review"',
    )}${studyDoc('docs/REVIEW_STUDY.md', 'Reproduce the experiment')}</div>`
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
    `<div class="study-tabs" role="group" aria-label="Choose a research study"><button class="study-tab ${
      state.studyTab === 'review' ? 'active' : ''
    }" data-action="study-tab" data-tab="review" aria-pressed="${state.studyTab === 'review'}">01 <span>Review
      classification</span></button><button class="study-tab ${
        state.studyTab === 'retrieval' ? 'active' : ''
      }" data-action="study-tab" data-tab="retrieval" aria-pressed="${state.studyTab === 'retrieval'}">02
      <span>Multilingual retrieval</span></button><button class="study-tab ${
        state.studyTab === 'generation' ? 'active' : ''
      }" data-action="study-tab" data-tab="generation" aria-pressed="${state.studyTab === 'generation'}">03 <span>Grounded
      generation</span></button></div><div class="study-content" id="study-content">${
        state.studyTab === 'generation'
          ? generationStudy()
          : state.studyTab === 'retrieval'
            ? retrievalStudy()
            : reviewStudy()
      }</div>`
  );
}

const KINDS = ['review', 'retrieval', 'generation'];
const known = kind => (KINDS.includes(kind) ? kind : 'review');

function openTab(target) {
  state.studyTab = known(target.dataset.tab);
  if (state.studyTab !== 'generation' && busy()) cancelGeneration(false);
  setView();
  $(`[data-action="study-tab"][data-tab="${state.studyTab}"]`)?.focus();
}

export const views = {studies};
export const actions = {
  'study-tab': openTab,
  'reload-studies': () => {
    state.studies.status = 'idle';
    render();
  },
  'download-study-markdown': target => downloadStudy(known(target.dataset.study), 'markdown'),
  'download-study-json': target => downloadStudy(known(target.dataset.study), 'json'),
  'load-generation': loadGeneration,
  'cancel-generation': () => cancelGeneration(),
  'reveal-generation': () => revealResult('generation-live-panel'),
  'download-live-generation': downloadLiveGeneration,
  'generation-example': showExample,
  'load-semantic': loadSemantic,
  'reveal-semantic': () => revealResult('semantic-search-panel'),
  'cancel-semantic': cancelSemantic,
};
export const forms = {
  'grounded-generation': runGeneration,
  'semantic-search': runSemanticSearch,
};

export function opened() {
  if (state.studies.status === 'idle') loadStudies();
}

const CONTROLS = [
  'studyCohort',
  'studyQuestionSplit',
  'studyQuestionLanguage',
  'studyQuestionKind',
  'studyCaseId',
  'studyRetrievalMethod',
  'studyGenerationSplit',
  'studyGenerationCaseId',
  'studyGenerationMethod',
];
document.addEventListener('change', event => {
  const target = nearest(event, '[data-study-control]');
  const key = target?.dataset.studyControl;
  if (!CONTROLS.includes(key)) return;
  state[key] = target.value;
  if (['studyQuestionSplit', 'studyQuestionLanguage', 'studyQuestionKind'].includes(key)) state.studyCaseId = '';
  if (key === 'studyGenerationSplit') state.studyGenerationCaseId = '';
  const id = target.id;
  setView();
  document.getElementById(id)?.focus({preventScroll: true});
});
document.addEventListener('input', event => {
  const field = nearest(event, '#generation-query');
  if (field && !busy()) state.generation.query = field.value;
});
window.addEventListener('hashchange', () => {
  if (location.hash.split('?')[0] !== '#studies' && busy()) cancelGeneration(false);
});
