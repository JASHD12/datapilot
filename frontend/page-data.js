/** Workbench pages: exploration, forecast and segments. */
import {mutate} from './workspace.js?v=0.10.0-5c61732c';
import {post} from './api-client.js?v=0.10.0-5c61732c';
import {bars, benchmarkFinding, lineChart, modelTable} from './charts.js?v=0.10.0-5c61732c';
import {profile, results, source, state, strip} from './state.js?v=0.10.0-5c61732c';
import {
  button,
  details,
  empty,
  esc,
  heading,
  limits,
  metric,
  note,
  number,
  panel,
  revealResult,
  table,
} from './ui.js?v=0.10.0-5c61732c';
import {options, viewChoice} from './views.js?v=0.10.0-5c61732c';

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
        : `${button('load-olist', 'Open Olist example')}${button('reset-demo', 'Load synthetic demo')}${button(
            'upload-dataset',
            'Upload CSV',
            true,
          )}`,
    ) +
    strip() +
    `<div class="metrics">${metric('Dataset rows', number(p.rows), 'Records in the active workspace', 'database')}${metric(
      'Columns',
      number(typeof p.columns === 'number' ? p.columns : p.column_count),
      `${number(p.numerical?.length)} numeric / ${number(p.categorical?.length)} categorical`,
    )}${metric(
      'Missing cells',
      number(p.missing_cells),
      'Missing values retained for inspection',
      'shield',
    )}${metric('Duplicate rows', number(p.duplicate_rows), 'Exact duplicates across all fields', 'models')}</div>` +
    `<div class="grid-two">${panel(
      'Order activity',
      source().kind === 'public'
        ? 'Daily purchase counts in the delivered-order modeling cohort.'
        : 'Observed daily row counts in the dataset.',
      windows + lineChart(visible),
      'RECORDED DAYS',
      peak
        ? `The busiest date shown was ${peak.date}, with ${number(peak.count)} ${unit}. These counts only cover recorded activity.`
        : '',
    )}${panel(
      'Category mix',
      'The longest bar represents the most common category shown. The labels come from the source.',
      bars(charts.categories),
      'DATA DISTRIBUTION',
    )}</div>` +
    `<div class="section-heading"><h2>Sample records</h2><p>First ${Math.min(12, p.preview?.length || 0)} rows · scroll
      to inspect all fields</p></div><section class="panel">${table(p.preview, null, 12)}</section>` +
    `<section class="panel space-top" id="field-quality"><div class="panel-head"><h2>Column quality</h2></div><div
      class="panel-body">${table(columns, null, columns.length)}${details(
        'Numerical summaries',
        p.summary || {},
      )}</div></section>` +
    note(source().description || 'Confirm the provenance and permitted use of uploaded data.')
  );
}

function forecast() {
  const f = results().forecast;
  const form = state.replay
    ? `<p class="sample-explainer">This is a saved historical forecast. Full-series retraining runs in the local Python app.</p>${button(
        'view-forecast',
        'View recorded forecast',
        true,
      )}`
    : `<form data-form="forecast" class="model-controls"><div class="field"><label for="forecast-date">DATE
      COLUMN</label><input id="forecast-date" name="date_column" value="${esc(f?.date_column || 'purchase_date')}"
  maxlength="128" required></div><button class="button primary">Run forecast</button></form>`;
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
    )}${panel(
      'Baseline comparison',
      'Mean absolute error (MAE) and root mean squared error (RMSE) measure misses in daily order counts. Smaller is better.',
      benchmarkFinding('forecast') + modelTable(f),
      'MAE / RMSE',
    )}</div>` +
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
  html += `<div class="metrics" id="recorded-segments" tabindex="-1">${metric(
    'Profiles analyzed',
    number(s.rows),
    'Rows in the active dataset',
  )}${metric('Clusters', number(s.cluster_count), 'Arbitrary K-means identifiers', 'segments')}${metric(
    'Silhouette',
    number(s.silhouette, 3),
    'Descriptive separation score',
    'models',
  )}${metric('Unusual profiles', number(s.anomaly_count), 'Isolation Forest flags', 'shield')}</div>`;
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
  html += `<div class="grid-equal" id="cluster-summary">${panel(
    'Cluster sizes',
    'Group numbers identify similar records. Larger groups contain more records, regardless of outlier score.',
    bars(groups.map(row => ({category: `Group ${row.cluster}`, count: row.count}))),
    'K-MEANS',
  )}
    ${panel(
      'Inside a cluster',
      'Choose a group to inspect the average input values in their original units.',
      picker +
        table(means) +
        details('Inputs and exclusions', {
          features: s.features,
          algorithm: s.algorithm,
          excluded_features: s.excluded_features,
        }),
      cluster ? `${number(cluster.count)} records` : '',
    )}</div>`;
  html +=
    panel(
      'Records to investigate',
      'Rows with the highest anomaly scores. Each flag needs human review.',
      table((s.anomalies || []).map(row => ({row: row.row, score: row.score, flagged: row.flagged, ...row.values}))),
      'TOP RECORDED SCORES',
    ) + limits(s.limitations);
  return html;
}

export const views = {explore, forecast, segments};
export const actions = {
  'view-forecast': () => revealResult('recorded-forecast'),
  'view-segments': () => revealResult('recorded-segments'),
  'run-segments': () => mutate(() => post('/api/segments'), 'Profile analysis completed.'),
};
export const forms = {
  forecast: data => mutate(() => post('/api/forecast', data), 'Forecast completed.'),
};
