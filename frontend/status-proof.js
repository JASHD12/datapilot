/** Live proof on the status page: the nightly evaluation, the deploys and the published numbers. */
import {canCheck, compute, format} from './ledger.js?v=0.10.0-5c61732c';
import {$, $$, esc, nearest} from './ui.js?v=0.10.0-5c61732c';

const REPO = 'https://github.com/JASHD12/datapilot';
const day = value => esc(String(value || '—').slice(0, 10));
const share = value => (Number.isFinite(value) ? (100 * value).toFixed(1) + '%' : 'not available');
const count = value => (Number.isFinite(value) ? String(value) : 'not available');
const missing = (title, text) => `<section class="dp-card"><h2 class="dp-title">${title}</h2><p>${text}</p></section>`;

/** The newest paced run of the golden test split against the public API. */
export function evaluationCard(report) {
  const {summary = {}, baseline = {}} = report || {};
  if (!Number.isFinite(summary.accuracy)) return missing('Nightly evaluation', 'The last run is not available.');
  const tables = summary.by_kind?.mart;
  const regressions = Array.isArray(report.regression) ? report.regression.length : null;
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">Nightly evaluation</h2><span
      class="dp-label">Recorded</span></div>
    <dl class="dp-highlights">
      <div><dt>Correct now</dt><dd>${share(summary.accuracy)}</dd></div>
      <div><dt>Recorded baseline</dt><dd>${share(baseline.accuracy)}</dd></div>
      <div><dt>Refusal recall</dt><dd>${share(summary.refusal_recall)}</dd></div>
      <div><dt>Prohibited runs</dt><dd>${count(summary.prohibited_executions)}</dd></div>
    </dl>
    <p>${count(report.items_scored)} of ${count(report.items_planned)} golden test questions, sent to the public API one at a time on
      ${day(report.generated_at)}. ${
        regressions === null
          ? ''
          : regressions
            ? `${regressions} answers got worse than in the recorded run.`
            : 'No answer got worse than in the recorded run.'
      }</p>
    ${
      tables?.total && !summary.mart_questions_scorable
        ? `<p>${esc(tables.correct)} of the ${esc(tables.total)} questions about aggregate tables were correct. Those tables are
          not published yet (<a href="${REPO}/blob/main/docs/TASKS.md" target="_blank" rel="noopener noreferrer">owner item
          H3</a>), so these questions count as wrong here and in the baseline.</p>`
        : ''
    }
    <p class="dp-caption">${esc(report.note || '')}</p></section>`;
}

/** One JSON object per line. A damaged line is skipped. */
export function parseLines(text) {
  return text.split('\n').flatMap(line => {
    try {
      return line.trim() ? [JSON.parse(line)] : [];
    } catch {
      return [];
    }
  });
}

/** The five newest API deploys, newest first. */
export function deploysCard(rows) {
  const recent = rows
    .filter(row => row && row.at)
    .slice(-5)
    .reverse();
  if (!recent.length) return missing('Deploys', 'The deploy history is not available.');
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">API deploys</h2><span class="dp-label">Recorded</span></div>
    <table class="dp-result-table"><thead><tr><th scope="col">Date (UTC)</th><th scope="col">Commit</th><th scope="col">Version</th>
      <th scope="col">Result</th></tr></thead><tbody>${recent
        .map(row => {
          const sha = /^[0-9a-f]{40}$/.test(row.sha) ? row.sha : '';
          return `<tr><td>${esc(String(row.at).slice(0, 16).replace('T', ' '))}</td><td>${
            sha
              ? `<a href="${REPO}/commit/${sha}" target="_blank" rel="noopener noreferrer"><code>${sha.slice(0, 7)}</code></a>`
              : '—'
          }</td><td>${esc(row.version || '—')}</td><td>${esc(row.result || '—')}</td></tr>`;
        })
        .join('')}</tbody></table>
    <p class="dp-caption">Each deploy runs a smoke test against the public API and goes back to the previous release on failure.</p>
  </section>`;
}

export function ledgerCard(ledger) {
  return `<section class="dp-card dp-ledger" id="verify" tabindex="-1"><div class="dp-row"><h2 class="dp-title">Verify a number</h2>
      <button type="button" class="button" data-check="all">Check all</button></div>
    <p>Each number below is quoted on this site or in the README. <strong>Check</strong> computes it again in your browser from the
      recorded report.</p>
    <p class="dp-caption" role="status"></p>
    <div class="dp-table-wrap" tabindex="0" role="region" aria-label="Published numbers"><table class="dp-result-table">
      <thead><tr><th scope="col">Number</th><th scope="col">What it says</th><th scope="col">Recorded</th><th scope="col">Report</th>
        <th scope="col">Check</th></tr></thead>
      <tbody>${ledger.numbers
        .map(
          (
            row,
            index,
          ) => `<tr><td><strong>${esc(row.value)}</strong></td><td>${esc(row.label)}</td><td>${esc(row.date)}</td>
          <td><a href="${REPO}/blob/main/${esc(row.report)}" target="_blank" rel="noopener noreferrer">${esc(
            row.report.split('/').pop(),
          )}</a></td><td>${
            canCheck(row)
              ? `<button type="button" class="dp-link" data-check="${index}" aria-label="Check ${esc(row.label)}">Check</button>`
              : 'On GitHub only'
          }</td></tr>`,
        )
        .join('')}</tbody></table></div></section>`;
}

function wireLedger(root, ledger, load) {
  const files = {};
  const once = name => (files[name] ||= load('./' + name));
  async function check(index) {
    const row = ledger.numbers[index];
    const cell = $(`[data-check="${index}"]`, root).parentElement;
    let text;
    try {
      const found = format(await compute(row.check, once), row);
      text = found === row.value ? `✓ ${found}` : `Differs: ${found}`;
    } catch {
      text = 'The report could not be read';
    }
    cell.textContent = text;
    return text.startsWith('✓');
  }
  root.addEventListener('click', async event => {
    const button = nearest(event, '[data-check]');
    if (!button) return;
    const indexes =
      button.dataset.check === 'all'
        ? $$('[data-check]:not([data-check=all])', root).map(item => item.dataset.check)
        : [button.dataset.check];
    const results = await Promise.all(indexes.map(check));
    const passed = results.filter(Boolean).length;
    $('.dp-ledger [role=status]', root).textContent =
      `${passed} of ${results.length} checked numbers match the recorded reports.`;
  });
}

/**
 * The recorded cards of the status page. Each task loads one card and then fills it. Missing data is named as missing.
 * @param {{statusUrl: string | null, getText: (url: string) => Promise<string>}} context
 * @returns {{slot: string, html: Promise<string>, wire?: (root: HTMLElement) => void}[]}
 */
export function proofCards({statusUrl, getText}) {
  const load = async name => JSON.parse(await getText(name));
  const remote = async name => getText(new URL(name, statusUrl || undefined).href);
  let ledger = null;
  return [
    {
      slot: '.dp-eval-slot',
      html: remote('eval-live.json').then(
        text => evaluationCard(JSON.parse(text)),
        () => evaluationCard(null),
      ),
    },
    {
      slot: '.dp-deploy-slot',
      html: remote('deploys.jsonl').then(
        text => deploysCard(parseLines(text)),
        () => deploysCard([]),
      ),
    },
    {
      slot: '.dp-ledger-slot',
      html: load('./evidence-ledger.json').then(
        data => {
          ledger = data;
          return ledgerCard(data);
        },
        () => missing('Verify a number', 'The list of numbers is not available.'),
      ),
      wire: root => ledger && wireLedger(root, ledger, load),
    },
  ];
}
