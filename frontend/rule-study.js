/** Does the simple deadline rule beat trained models? Two datasets side by side (scripts/build_rule_study.py). */
import {benchmarkTable, number} from './analyst-ui.js?v=0.10.0-07304778';
import {readJSON} from './api-client.js?v=0.10.0-07304778';
import {esc} from './ui.js?v=0.10.0-07304778';

const docs = 'https://github.com/JASHD12/datapilot/blob/main/docs';

const HEADLINES = {
  'the simple rule holds': 'The simple rule won on both datasets',
  'the simple rule does not hold': 'The simple rule won once and lost once',
  'not settled': 'The simple rule won on Olist; the second test is not settled',
};

export function ruleStudyMarkup(study) {
  const {olist, lade} = study.datasets;
  const headline = HEADLINES[lade.verdict];
  if (!headline || !study.rows.every(row => Number.isInteger(row.olist) && Number.isInteger(row.lade))) {
    throw new Error('Invalid rule study.');
  }
  const cell = (caught, data) => `${number(caught)} (${number((100 * caught) / data.late, 1)}%)`;
  const table = benchmarkTable(
    'Late jobs caught when 5% can be checked',
    'In brackets: the share of all late jobs in the test period.',
    ['Order of checking', olist.name, lade.name],
    [
      ...study.rows.map(row => [row.name, cell(row.olist, olist), cell(row.lade, lade)]),
      [
        'Random (expected)',
        cell(Math.round(olist.random_expected), olist),
        cell(Math.round(lade.random_expected), lade),
      ],
    ],
    `${olist.name}: ${olist.task.toLowerCase()}, one list of ${number(olist.items)} orders, ${number(olist.late)} late, ` +
      `${number(olist.checks)} checks. ${lade.name}: ${lade.task.toLowerCase()}, one list per city and hour over ` +
      `${lade.days} days, ${number(lade.items)} jobs, ${number(lade.late)} late, ${number(lade.checks)} checks. ` +
      'The two tests are separate; do not add or average them.',
  );
  return `<p class="eyebrow">Which late jobs to check first</p>
    <h2 class="dp-title">${esc(headline)}</h2>
    ${table}
    <p class="dp-caption">With one Olist list per day no difference shows. Finding late jobs does not show that a check prevents a delay.
      LaDe-P data by Cainiao, used non-commercially; only totals are shown.</p>
    <p><a href="${docs}/BENCHMARKS.md" target="_blank" rel="noopener noreferrer">Full results ↗</a>
    · <a href="${docs}/EXPERIMENT_PROTOCOL_LADE.md" target="_blank" rel="noopener noreferrer">Rules set before scoring ↗</a></p>`;
}

export async function loadRuleStudy(panel, signal) {
  try {
    const study = await readJSON('./rule-study.json', {signal, timeout: 6000});
    if (!signal.aborted) panel.innerHTML = ruleStudyMarkup(study);
  } catch {
    if (!signal.aborted) panel.innerHTML = '<p>The rule comparison could not be loaded.</p>';
  }
  panel.removeAttribute('aria-busy');
}
