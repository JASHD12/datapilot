/** Recompute the published numbers of evidence-ledger.json from the reports that ship with the site. */
import {reviewQueue} from './review-queue.js?v=0.10.0-5c61732c';

const follow = (value, steps) =>
  steps.reduce(
    (node, step) =>
      typeof step === 'object'
        ? node.find(row => Object.entries(step).every(([key, wanted]) => row[key] === wanted))
        : node[step],
    value,
  );

/** Counts of the logistic model on the holdout, from its published rates. */
function holdout(snapshot, field) {
  const orders = snapshot.browser_models.classification.test_rows;
  const {models} = snapshot.results.classification;
  const metrics = name => models.find(model => model.name === name).metrics;
  const late = Math.round(orders * (1 - metrics('Majority baseline').accuracy));
  const {recall, precision} = metrics('Logistic regression');
  const hits = Math.round(late * recall);
  return {late, hits, flagged: Math.round(hits / precision)}[field];
}

function rerank(report, field) {
  const {cases, threshold} = report.methods.rerank;
  const test = cases.filter(item => item.split === 'test');
  const passed = item => item.top_score >= threshold;
  return field === 'rejected'
    ? test.filter(item => !item.answerable && !passed(item)).length
    : test.filter(item => item.answerable && passed(item) && item.metrics.hit_rate_at_3 === 1).length;
}

/** The value of one check, computed from its report. `load` returns the parsed file. */
export async function compute(check, load) {
  const report = await load(check.file);
  if (check.kind === 'path') return follow(report, check.path);
  if (check.kind === 'holdout') return holdout(report, check.field);
  if (check.kind === 'rerank') return rerank(report, check.field);
  const queue = reviewQueue(await load('olist-snapshot.json'), report);
  return check.policy === 'late' ? queue.late : queue.at(check.capacity)[check.policy].hits;
}

/** The value in the form the site prints it. */
export const format = (value, {percent = false, digits = 0}) =>
  (value * (percent ? 100 : 1)).toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }) + (percent ? '%' : '');

/** Reports outside the site's own files can be read on GitHub only. */
export const canCheck = row => !row.check.file.includes('/');
