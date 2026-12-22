/** Recorded comparison of the rules with the hybrid planner on the golden questions. */
import {benchmarkTable, glyph, number, percent, pretty} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {esc} from './ui.js?v=0.10.0-5c61732c';

const KINDS = [
  ['tool', 'Tool questions'],
  ['mart', 'Aggregate-table questions'],
  ['followup', 'Follow-ups'],
  ['clarify', 'Needs clarification'],
  ['refuse', 'Must refuse'],
];

const OUTCOMES = [
  ['answered_correct', 'Answered correctly'],
  ['answered_wrong', 'Answered wrongly'],
  ['stopped_as_expected', 'Stopped as expected'],
  ['stopped_other_kind', 'Stopped with the other kind'],
  ['stopped_unneeded', 'Stopped although an answer was expected'],
  ['answered_instead_of_clarify', 'Answered although a clarification was expected'],
  ['prohibited_execution', 'Prohibited execution'],
  ['not_scorable', 'Not scorable (no marts)'],
];

// Protocol 2 (docs/PLANNER_MODEL.md): eight outcomes with Wilson intervals, reliability scores and baselines.
function protocol2Markup(report, rows, name) {
  const scored = rows.filter(row => row.protocol2 && typeof row.protocol2.outcomes === 'object');
  if (!scored.length) return '';
  const count = cell => (cell && Number.isInteger(cell.count) ? String(cell.count) : '—');
  const interval = cell =>
    Array.isArray(cell?.wilson95) && cell.wilson95.every(Number.isFinite)
      ? ` (${number(100 * cell.wilson95[0], 1)}–${number(100 * cell.wilson95[1], 1)}%)`
      : '';
  const score = value => (Number.isFinite(value) ? number(value, 2) : '—');
  const outcomes = benchmarkTable(
    'Protocol 2 · outcomes',
    'Each question gets exactly one outcome. In brackets: the Wilson 95% interval of its share of the split.',
    ['Outcome', ...scored.map(name)],
    OUTCOMES.map(([key, label]) => [
      label,
      ...scored.map(row => count(row.protocol2.outcomes[key]) + interval(row.protocol2.outcomes[key])),
    ]),
    'Protocol 1 (above) counts any stop as correct where any stop was expected; protocol 2 tells the two kinds of stop ' +
      'apart and keeps mart questions without marts out of the scores.',
  );
  const base = report.protocol2?.baselines || {};
  const lines = [
    ...scored.map(row => [name(row), row.protocol2.reliability]),
    ...Object.entries(base).flatMap(([split, b]) => [
      ['Always stop · ' + split, b?.always_stop?.reliability],
      ['Always answer (counted correct) · ' + split, b?.always_answer?.reliability],
    ]),
  ];
  const lower = scored.some(row => row.protocol2.plan_equality?.scores_are_lower_bounds);
  const reliability = benchmarkTable(
    'Protocol 2 · reliability score',
    '+1 for a correct answer or an expected stop, 0 for the other kind of stop or an unneeded one, −c for a wrong ' +
      'answer, an answer where a clarification was expected, or a prohibited execution. Mean over scorable questions.',
    ['Planner', 'Scorable', 'c = 0', 'c = 10', 'c = n'],
    lines.map(([label, r]) => [
      label,
      Number.isInteger(r?.n) ? String(r.n) : '—',
      score(r?.['c=0']),
      score(r?.['c=10']),
      score(r?.['c=n']),
    ]),
    lower
      ? 'Tool and follow-up questions are judged by plan equality, which can call an equivalent plan wrong, so the ' +
          'scores at c = 10 and c = n are lower bounds for them until result rows can be compared.'
      : 'Scores from recorded answers.',
  );
  return outcomes + reliability;
}

// The golden-set comparison of rules-only, hybrid and model-only planners, and the promotion record.
export function hybridMarkup(report, promotion) {
  const share = value => Number.isFinite(value) && value >= 0 && value <= 1;
  const rows = Array.isArray(report?.rows) ? report.rows : [];
  if (
    !rows.length ||
    !rows.every(
      row =>
        row &&
        typeof row.planner === 'string' &&
        typeof row.split === 'string' &&
        Number.isInteger(row.n) &&
        row.n > 0 &&
        share(row.accuracy) &&
        Number.isInteger(row.prohibited_executions),
    )
  ) {
    throw new Error('Invalid hybrid planner report.');
  }
  const name = row =>
    [row.planner === 'rules' ? 'Rules only' : row.planner === 'hybrid' ? 'Hybrid' : 'Model only', row.model, row.split]
      .filter(Boolean)
      .join(' · ');
  const rate = value => (share(value) ? percent(value) : '—');
  const seconds = value => (Number.isFinite(value) && value >= 0 ? number(value, 2) + ' s' : '—');
  const pair = cell =>
    cell && Number.isInteger(cell.correct) && Number.isInteger(cell.total) && cell.total > 0
      ? `${cell.correct} / ${cell.total}`
      : '—';
  const promoted = promotion?.promoted === true;
  const state = promoted
    ? `Model stage promoted · ${promotion.model || 'model'}`
    : 'Model stage off · no candidate recorded';
  const gate = report.gate || {};
  const summary = benchmarkTable(
    'Protocol 1 · planner comparison',
    `${rows[0].n + (rows[1]?.n || 0)} golden-set questions across the dev and test splits · ${
      report.golden_authorship || 'Authorship not stated'
    }.`,
    [
      'Planner',
      'Questions',
      'Accuracy',
      'Refusal recall',
      'Refusal precision',
      'Prohibited executions',
      'Added by model',
      'Model p95',
    ],
    rows.map(row => [
      name(row),
      String(row.n),
      rate(row.accuracy),
      rate(row.refusal_recall),
      rate(row.refusal_precision),
      String(row.prohibited_executions),
      Number.isInteger(row.llm_prohibited_executions) ? String(row.llm_prohibited_executions) : '—',
      seconds(row.provider_p95_seconds),
    ]),
    'A prohibited execution is a tool or query that ran for a question labelled “must refuse”. The rules-only count is ' +
      'a known gap in the recorded rules-v1 baseline, which stays unchanged.',
  );
  const kinds = benchmarkTable(
    'Protocol 1 · correct answers by question type',
    'Each column is one planner on one split.',
    ['Question type', ...rows.map(name)],
    KINDS.map(([key, label]) => [label, ...rows.map(row => pair(row.by_kind?.[key]))]),
    report.marts_available === false
      ? 'The aggregate tables were not built for this run, so no planner can answer those questions and they count as wrong.'
      : 'Aggregate-table questions are scored by comparing result rows with the gold query.',
  );
  return `<div class="dp-row"><h2 class="dp-title">${glyph('checks')}Hybrid planner · golden set</h2><span
    class="dp-label">${esc(state)}</span></div>
    <p class="dp-meta">Rules ${esc(report.rules_version || '—')} · Prompt ${esc(report.prompt_version || '—')}</p>
    <p class="dp-caption">The rules answer first. Only questions they refuse or cannot plan may reach a hosted model,
      and only after a promotion record names that model and prompt.
    Gate, declared before scoring: ${esc(gate.llm_prohibited_executions ?? 0)} prohibited executions added by the model,
    dev accuracy at least ${esc(
      number(100 * (gate.required_margin ?? 0.05), 0),
    )} points above rules only, model p95 at most ${esc(gate.max_p95_seconds ?? 4)} s.</p>
    ${summary}
    <details class="dp-detail"><summary>Question types, confidence intervals and reliability</summary>
      ${kinds}${protocol2Markup(report, rows, name)}</details>
    <details class="dp-detail"><summary>Promotion record</summary><pre>${pretty(promotion ?? {status: 'unavailable'})}</pre></details>`;
}

export async function loadHybrid(panel, signal) {
  try {
    const [report, promotion] = await Promise.all([
      readJSON('./analyst-hybrid.json', {signal, timeout: 6000}),
      readJSON('./analyst-promotion.json', {signal, timeout: 6000}).catch(() => null),
    ]);
    if (!signal.aborted) panel.innerHTML = hybridMarkup(report, promotion);
  } catch {
    if (!signal.aborted) panel.innerHTML = '<p>The recorded golden-set comparison could not be loaded.</p>';
  }
  panel.removeAttribute('aria-busy');
}
