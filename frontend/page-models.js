/** Workbench page: recorded model comparisons, sample training and one prediction. */
import {runSampleComparison} from './sample-training.js?v=0.10.0-5c61732c';
import {mutate} from './workspace.js?v=0.10.0-5c61732c';
import {post} from './api-client.js?v=0.10.0-5c61732c';
import {bars, benchmarkFinding, modelTable} from './charts.js?v=0.10.0-5c61732c';
import {linearPredict} from './review-queue.js?v=0.10.0-5c61732c';
import {render, results, source, state, strip} from './state.js?v=0.10.0-5c61732c';
import {
  button,
  details,
  empty,
  esc,
  heading,
  limits,
  note,
  number,
  panel,
  revealResult,
  toast,
} from './ui.js?v=0.10.0-5c61732c';

function taskResult(result) {
  if (!result) return '';
  const split = result.split || {};
  return `<div class="result-block" id="recorded-${esc(result.task)}" tabindex="-1">${panel(
    `${result.task === 'classification' ? 'Classification' : 'Regression'} comparison`,
    `Target: ${result.target} · ${split.method || 'Recorded split'}`,
    modelTable(result),
    'FULL-DATA RECORDED METRICS',
  )}
  <div class="grid-equal space-top">${panel(
    'Inputs and validation',
    'Inspect what the models were allowed to see.',
    `<dl class="stat-list"><div><dt>Training rows</dt><dd>${number(result.train_rows)}</dd></div><div><dt>Holdout
      rows</dt><dd>${number(result.test_rows)}</dd></div></dl><div class="stack-list">${(result.features || [])
        .map(feature => `<span class="stack-chip">${esc(feature)}</span>`)
        .join('')}</div>${details('Split and feature exclusions', {
        split,
        excluded_features: result.excluded_features,
        selection_method: result.selection_method,
      })}${details('Model definitions', result.model_definitions || [])}`,
    'TIME BOUNDARY',
  )}${panel(
    'Feature importance',
    'Feature importance measures association. It cannot establish causation.',
    bars(result.feature_importance || [], 'feature', 'importance'),
    'PREDECLARED MODEL',
  )}</div>${limits(result.limitations)}${details(
    'Run provenance',
    result.provenance || {data_provenance: result.data_provenance},
  )}${details('Holdout examples', result.predictions || [])}</div>`;
}

function sampleResult(task) {
  const pending = state.samplePending?.task === task;
  const result = state.sampleResults[task];
  const failure = state.sampleErrors[task];
  if (pending)
    return `<div class="sample-status" role="status"><span class="loader"></span><p>Loading the Olist sample and
      training three models in your browser…</p></div>`;
  if (failure) return `<div class="sample-error" role="alert">${esc(failure)} You can retry the comparison.</div>`;
  if (!result) return '';
  return `<section class="sample-result" id="sample-${task}" tabindex="-1"><div class="eyebrow">LIVE BROWSER SAMPLE RESULT</div><h3>${
    task === 'regression' ? 'Delivery-duration' : 'Late-delivery'
  } comparison complete</h3><p>${number(result.train_rows)} earlier training orders · ${number(result.test_rows)} later
    holdout orders · seed 42 · ${number(result.runtime_ms / 1000, 2)} seconds. ${
      task === 'regression'
        ? 'MAE and RMSE are in days.'
        : 'Precision and recall use late delivery as the positive class.'
    }</p>${modelTable(result)}${details('Sample split, algorithms and provenance', {
      split: result.split,
      model_definitions: result.model_definitions,
      provenance: result.provenance,
    })}${limits(result.limitations)}</section>`;
}

function comparisonCard(task, title, description) {
  const target = results()[task]?.target || (task === 'classification' ? 'delivery_late' : 'delivery_days');
  const browserTraining = state.replay && source().kind === 'public';
  const unavailable = state.replay && !browserTraining;
  return `<section class="model-card"><div class="eyebrow">${
    task === 'classification' ? 'BINARY CLASSIFICATION' : 'REGRESSION'
  }</div><h2>${title}</h2><p>${description}</p>${benchmarkFinding(task)}${
    browserTraining
      ? '<p class="sample-explainer">Train on 1,600 historical Olist orders and evaluate on 400 later orders, entirely ' +
        'in your browser. The full-data benchmark stays separate below.</p>'
      : unavailable
        ? '<p class="sample-explainer">This workspace contains recorded comparisons. Open the Olist example to train a ' +
          'small sample in your browser.</p>'
        : ''
  }<form data-form="train-${task}" class="model-controls"><div class="field"><label for="${task}-target">TARGET COLUMN${
    browserTraining ? ' · FIXED DEMO TARGET' : ''
  }</label><input id="${task}-target" name="target" value="${esc(target)}" required maxlength="128"
    ${state.replay ? 'readonly' : ''}></div>${
      unavailable
        ? button('view-comparison', 'View recorded comparison', true, `data-task="${task}"`)
        : `<button class="button primary" ${state.samplePending ? 'disabled' : ''}>${
            state.samplePending?.task === task
              ? 'Training sample…'
              : browserTraining
                ? 'Run sample comparison'
                : 'Run comparison'
          }</button>`
    }</form>${sampleResult(task)}</section>`;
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
    `<div class="model-intro">${comparisonCard(
      'classification',
      source().kind === 'public' ? 'Will the order be late?' : 'Predict an outcome',
      'Compare a majority baseline, logistic regression and a random forest on a binary target.',
    )}${comparisonCard(
      'regression',
      source().kind === 'public' ? 'How long will delivery take?' : 'Estimate a quantity',
      'Compare a median baseline, ridge regression and a random forest on a numeric target.',
    )}</div>` +
    inferencePanel() +
    (results().classification || results().regression
      ? taskResult(results().classification) + taskResult(results().regression)
      : panel(
          'Your experiment results',
          '',
          empty('No comparisons yet', 'Run a comparison above. Metrics and model assumptions will appear here.'),
        )) +
    note(
      'The initial delivery workflow excludes known post-outcome fields. Column-name checks cannot prove that arbitrary ' +
        'uploaded data are free from leakage. Confirm the prediction-time availability of every input.',
    )
  );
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
        `<div class="field"><label for="predict-${esc(name)}">${esc(names[name] || name)}</label><input
          id="predict-${esc(name)}" type="number" name="${esc(name)}" min="0" step="${name === 'items_count' ? '1' : '0.01'}" value="${esc(
            state.predictionInputs?.[name] ?? defaults[name] ?? 0,
          )}" required></div>`,
    )
    .join('');
  let prediction = '';
  if (state.prediction)
    prediction = `<div class="prediction-output"><div><span>Uncalibrated late-delivery
      score</span><strong>${number(state.prediction.probability, 3)}</strong><small>Logistic regression · ${
        state.prediction.probability >= (c.threshold ?? 0.5) ? 'late flag' : 'on-time flag'
      } at threshold ${number(c.threshold ?? 0.5, 2)}</small></div><div><span>Delivery-duration
      estimate</span><strong>${number(state.prediction.duration, 2)} <small>days</small></strong><small>Ridge regression ·
  historical model</small></div></div>${note(
    state.prediction.warning ||
      'This balanced classifier score is not a calibrated probability. These illustrative historical models were ' +
        'trained on delivered orders and do not represent canceled or undelivered orders.',
  )}`;
  return `<section class="panel inference-panel"><div class="panel-head"><div><h2>Try an order prediction</h2><p
    class="panel-subtitle">Real trained linear models run in your browser. Inputs stay on your device.</p></div><span
  class="panel-tag">LIVE BROWSER INFERENCE</span></div><div class="panel-body"><form data-form="predict-order"><div
  class="prediction-fields">${inputs}</div><button class="button primary">Calculate prediction</button></form>${prediction}${details(
    'Interactive model provenance',
    {
      classification: c.model || c.name || 'Logistic regression',
      regression: bundle.regression.model || bundle.regression.name || 'Ridge regression',
      cutoff: c.cutoff,
      metrics: c.metrics,
      limitations: c.limitations,
    },
  )}</div></section>`;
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
      return range && (cleaned[name] < Number(range.min ?? range[0]) || cleaned[name] > Number(range.max ?? range[1]));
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

function train(task, target) {
  if (state.replay && source().kind === 'public') return runSampleComparison(task, target);
  return mutate(() => post('/api/models/train', {task, target}), 'Model comparison completed.');
}

export const views = {models};
export const actions = {
  'view-comparison': target => revealResult('recorded-' + target.dataset.task),
};
export const forms = {
  'predict-order': data => {
    predictOrder(data);
    render();
  },
  'train-classification': data => train('classification', data.target),
  'train-regression': data => train('regression', data.target),
};
