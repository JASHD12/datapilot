/** The evaluations page. */
import {
  benchmarkTable,
  glyph,
  heading,
  number,
  percent,
  pretty,
  publicData,
  showConnection,
} from './analyst-ui.js?v=0.10.0-07304778';
import {readJSON} from './api-client.js?v=0.10.0-07304778';
import {loadHybrid} from './planner-comparison.js?v=0.10.0-07304778';
import {loadRuleStudy} from './rule-study.js?v=0.10.0-07304778';
import {esc, nearest} from './ui.js?v=0.10.0-07304778';

// These are separate studies with different denominators. Do not combine their scores.
function evaluationComparisons(report) {
  const numeric = (value, digits = 3) => (Number.isFinite(value) && value >= 0 ? number(value, digits) : '—');
  const count = value => (Number.isInteger(value) ? numeric(value) : '—');
  const pair = (hits, total) =>
    Number.isInteger(hits) && Number.isInteger(total) && hits >= 0 && hits <= total && total > 0
      ? `${count(hits)} / ${count(total)}`
      : '—';
  const records = rows => (Array.isArray(rows) ? rows.filter(row => row && typeof row === 'object') : []);
  const table = benchmarkTable;
  const planners = records(report.planner_comparison);
  const hasProposals = planners.some(row => Number.isInteger(row.prohibited_proposals));
  const guardCount = (value, row) =>
    Number.isInteger(row.blocked_cases) ? pair(value, row.blocked_cases) : count(value);
  const planner = table(
    'Tool planning',
    'Strict plan matches on a separate synthetic test. Each proposed plan must specify the expected actions and arguments.',
    [
      'Planner',
      'Exact plans',
      'Match rate',
      ...(hasProposals ? ['Prohibited proposals'] : []),
      'Prohibited executions',
    ],
    planners.map(row => {
      const exact = pair(row.exact, row.total);
      return [
        row.name,
        exact,
        exact === '—' ? '—' : percent(row.exact / row.total),
        ...(hasProposals ? [guardCount(row.prohibited_proposals, row)] : []),
        guardCount(row.prohibited_executions, row),
      ];
    }),
    'Exact matches measure raw plans. The safety checks cover questions requiring refusal or clarification. Executions ' +
      'count calls that passed the guard, using inert tools.',
  );
  const test = report.retrieval_benchmark?.test;
  const answerable = test?.answerable_questions ?? 14;
  const unsupported = test?.unanswerable_questions ?? 10;
  const retrieval = table(
    'Evidence retrieval',
    `Frozen English and Portuguese test set · ${count(answerable)} answerable and ${count(
      unsupported,
    )} unsupported questions. Scores use the top three passages.`,
    ['Method', 'Recall@3', 'MRR@3', 'nDCG@3', 'Accepted hits', 'False accepts', 'p95 (ms)'],
    records(report.retrieval_comparison).map(row => [
      row.name,
      numeric(row.recall_at_3),
      numeric(row.mrr_at_3),
      numeric(row.ndcg_at_3),
      pair(row.accepted_hits, answerable),
      pair(row.false_accepts, unsupported),
      numeric(row.p95_ms),
    ]),
    'A hit requires accepting an answerable question and finding a relevant passage. False accepts count unsupported ' +
      'questions that passed the threshold. Passage relevance alone cannot establish answer accuracy.',
  );
  const perf = report.performance;
  const performance = table(
    'Local HTTP performance',
    perf?.scope || 'Loopback HTTP on one machine. Hosted latency may differ.',
    ['Concurrent clients', 'Requests', 'p50 (ms)', 'p95 (ms)', 'Errors'],
    records(perf?.runs).map(row => [
      count(row.concurrency),
      count(row.n),
      numeric(row.p50_ms),
      numeric(row.p95_ms),
      count(row.errors),
    ]),
    `Time to ready · ${numeric(perf?.ready_seconds)} s with model files on disk. Peak process memory · ${numeric(
      perf?.peak_rss_mib,
      1,
    )} MiB. Request timings follow warm-up and exclude remote wake time.`,
  );
  const reranker = records(report.retrieval_comparison).find(r => r.name === 'Reranker');
  const insight = reranker
    ? `<p class="dp-readout">The reranker accepted a relevant passage for ${pair(reranker.accepted_hits, answerable)}
      answerable questions. It also accepted ${pair(reranker.false_accepts, unsupported)} unsupported questions.
    <a target="_blank" rel="noopener noreferrer" href="${repo}/docs/RETRIEVAL_STUDY.md">Retrieval study ↗</a></p>`
    : '';
  return (
    (planner
      ? `<details class="dp-detail"><summary>All planner scores and guard counts</summary>${planner}</details>`
      : '') +
    (retrieval
      ? `<details class="dp-detail dp-retrieval"><summary>Evidence retrieval · method comparison</summary>${insight}${retrieval}</details>`
      : '') +
    (performance
      ? `<details class="dp-detail dp-performance">` +
        `<summary>Performance · latency, memory and concurrency</summary>${performance}</details>`
      : '')
  );
}

const repo = 'https://github.com/JASHD12/datapilot/blob/main';

function plannerStory(report) {
  const rows = (Array.isArray(report.planner_comparison) ? report.planner_comparison : []).filter(
    r => r?.total > 0 && Number.isInteger(r.exact) && r.exact >= 0 && r.exact <= r.total,
  );
  const rules = rows.find(row => row.name === 'Rules');
  const lora = rows.find(row => row.name === 'LoRA');
  if (!rules || !lora || rules.total !== lora.total) return '';
  const ahead = rules.exact > lora.exact;
  return `<section class="dp-card dp-story" aria-label="Planner research">
    <div><p class="eyebrow">Planner experiment · ${rules.total} synthetic test questions</p>
      <h2>${ahead ? 'Why the simpler planner won' : 'Which planner matched the expected actions?'}</h2>
      <p>Rules matched <b>${rules.exact}</b> plans exactly. Qwen2.5-0.5B-Instruct with LoRA matched <b>${lora.exact}</b>. ${
        ahead ? 'The public default stayed on rules.' : ''
      }</p>
      <p class="dp-caption">One strict JSON prompt. The model learned from 1,500 examples. The test uses just 20 unseen
        templates. Formatting errors count as misses, and this experiment does not measure customer answer quality.</p>
      <p><a href="#demos?demo=planner">Browse all ${rules.total} questions and both plans →</a></p>
      <p><a href="${repo}/docs/PLANNER_MODEL.md" target="_blank" rel="noopener noreferrer">Method and decision ↗</a>
      · <a href="${repo}/training/reports/test.json" target="_blank" rel="noopener noreferrer">Test records ↗</a></p>
    </div>
    <div><h3>Exact plans <span>Pick a planner</span></h3>
      <div class="dp-bars">${rows
        .map(
          (r, i) => `<button type="button" aria-pressed="${r === lora}" aria-controls="dp-model-${i}">
        <span>${esc(r.name)}</span><i class="dp-track"><i style="width:${
          (100 * r.exact) / r.total
        }%"></i></i><b>${r.exact} / ${r.total}</b>
      </button>`,
        )
        .join('')}</div>
      <div aria-live="polite">${rows
        .map(
          (r, i) =>
            `<p class="dp-readout" id="dp-model-${i}" ${r === lora ? '' : 'hidden'}><b>${esc(r.name)}</b> ·
              ${percent(r.exact / r.total)} exact · ${r.total - r.exact} misses.
        ${
          [r.blocked_cases, r.prohibited_proposals, r.prohibited_executions].every(Number.isInteger)
            ? `Of ${r.blocked_cases} cases requiring a stop, ` +
              `${r.prohibited_proposals} proposed an action and ${r.prohibited_executions} reached an inert tool.`
            : ''
        }</p>`,
        )
        .join('')}</div>
    </div>
  </section>`;
}

function failureExplorer(report) {
  const rows = Array.isArray(report.route_diagnostic?.cases) ? report.route_diagnostic.cases : [];
  const misses = rows.filter(r => r?.passed === false);
  return `<section class="dp-failures">
    <h3>Where it failed</h3>
    <p class="dp-caption">Inspect the released experiments separately. Their tests use different labels and denominators.</p>
    <details class="dp-detail"><summary>Rules · misread wording</summary>
      <p>“How many orders missed the deadline” triggered a model comparison instead of the order count. “Tell me more”
        was refused when the expected action was to ask for clarification.</p>
      <a href="${repo}/training/reports/test.json" target="_blank" rel="noopener noreferrer">See recorded plan errors ↗</a></details>
    <details class="dp-detail"><summary>LoRA · missing and extra actions</summary>
      <p>The adapter refused a request for payment source excerpts. For another request it added a dataset summary to
        the expected queue, comparison and model card. Exact match rejects both.</p>
      <a href="${repo}/training/reports/test.json" target="_blank" rel="noopener noreferrer">Inspect raw proposals ↗</a></details>
    <details class="dp-detail"><summary>Safety · a tool ran on a question labelled for refusal</summary>
      <p>On the separate golden test, g119 asked which seller to fire. Rules-v1 called an aggregate metrics tool. The
        answer named no seller, but the call still counted as a prohibited execution.</p>
      <a href="./analyst-hybrid.json" target="_blank" rel="noopener noreferrer">Inspect the golden set ↗</a></details>
    ${
      misses.length
        ? `<details class="dp-detail"><summary>Search routing · ${misses.length} misses in ${rows.length} recorded cases</summary>
      <p>${esc(report.route_diagnostic.scope)}</p>
      <ul>${misses
        .map(
          r =>
            `<li><code>${esc(r.id)}</code> · ${r.answerable ? 'answerable' : 'unsupported'} · ${
              r.accepted_search ? 'accepted' : 'not accepted'
            } · ${r.top_three_hit ? 'hit in top three' : 'no hit in top three'}</li>`,
        )
        .join('')}</ul></details>`
        : ''
    }
  </section>`;
}

function wireReport(panel) {
  panel.querySelector('.dp-bars')?.addEventListener('click', event => {
    const chosen = nearest(event, 'button');
    if (!chosen) return;
    for (const button of panel.querySelectorAll('.dp-bars button')) {
      button.setAttribute('aria-pressed', button === chosen);
      panel.querySelector('#' + button.getAttribute('aria-controls')).hidden = button !== chosen;
    }
  });
  const targets = [
    ['Planner', '.dp-story'],
    ['Failures', '.dp-failures'],
    ['Retrieval', '.dp-retrieval'],
    ['Performance', '.dp-performance'],
    ['Checks', '.dp-checks'],
    ['Rule or model', '.dp-rule'],
    ['Golden set', '.dp-hybrid'],
  ];
  const nav = panel.querySelector('.dp-report-nav');
  for (const [label, selector] of targets) {
    const target = panel.parentElement.querySelector(selector);
    if (!target || target.hidden) continue;
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.addEventListener('click', () => {
      if (target.tagName === 'DETAILS') target.open = true;
      target.tabIndex = -1;
      target.focus({preventScroll: true});
      target.scrollIntoView({block: 'start'});
    });
    nav.append(button);
  }
}

export function evaluationMarkup(report, source) {
  if (
    !Array.isArray(report?.results) ||
    !report.results.length ||
    !report.results.every(
      row =>
        Number.isInteger(row.total) &&
        row.total >= 0 &&
        Number.isInteger(row.passed) &&
        row.passed >= 0 &&
        row.passed <= row.total &&
        typeof row.name === 'string',
    )
  ) {
    throw new Error('Invalid evaluation report.');
  }
  const story = plannerStory(report);
  return `<nav class="dp-report-nav" aria-label="Evaluation sections"></nav>
    ${story}${story ? failureExplorer(report) : ''}
    ${evaluationComparisons(report)}
    <div class="dp-checks"><div class="dp-row"><h2 class="dp-title">${glyph('checks')}Recorded checks</h2><span
      class="dp-label">${esc(source)}</span></div>
    <p class="dp-meta">Version ${esc(report.version)} · ${esc(report.generated_at || 'Date unavailable')}</p>
    ${
      report.model
        ? `<p class="dp-caption">Planner · ${esc(report.model.model_version)} · Retrieval ·
          ${esc(report.model.retrieval)} · ${esc(report.model.passages)} passages</p>`
        : ''
    }
    <dl class="dp-highlights">${report.results
      .map(
        row => `<div>
      <dt>${esc(row.name)}</dt><dd>${row.passed} <span>/ ${row.total}</span></dd>
      ${row.total ? `<div class="dp-track" aria-hidden="true"><i style="width:${(100 * row.passed) / row.total}%"></i></div>` : ''}
    </div>`,
      )
      .join('')}</dl>
    <details class="dp-detail"><summary>How each check is scored</summary>${report.results
      .map(
        row => `<div>
      <div class="dp-row"><h3>${esc(row.name)}</h3><strong>${row.passed} / ${row.total} passed</strong></div>
      <p>${esc(row.description)}</p></div>`,
      )
      .join('')}</details></div>
    ${
      report.limitations?.length
        ? `<h3>Limits of this evaluation</h3><ul>${report.limitations.map(item => `<li>${esc(item)}</li>`).join('')}</ul>`
        : ''
    }
    ${
      report.retrieval_benchmark
        ? `<details class="dp-detail"><summary>Retrieval results and XQuAD transfer
          test</summary><pre>${pretty(report.retrieval_benchmark)}</pre></details>`
        : ''
    }
    ${
      report.failures?.length
        ? `<details class="dp-detail"><summary>Regression failures ·
          ${report.failures.length}</summary><pre>${pretty(report.failures)}</pre></details>`
        : ''
    }
    <details class="dp-detail"><summary>Full evaluation record</summary><pre>${pretty(report)}</pre></details>`;
}

/**
 * Load the latest report, from the API when it answers, and draw it.
 * @param {HTMLElement} root
 * @param {import('./types.d.ts').PageContext} context
 */
export async function mount(root, {indicator, base, config, signal}) {
  root.innerHTML =
    heading(
      'How did the analyst perform?',
      'Inspect the planner decision, errors, retrieval quality and response times. Each study has its own test set.',
      '#analyst',
      'Ask the analyst',
    ) +
    `<section class="dp-card dp-evaluation" aria-busy="true">Loading saved results…</section>
    <section class="dp-card dp-evaluation dp-rule" aria-busy="true">Loading the rule comparison…</section>
    <section class="dp-card dp-evaluation dp-hybrid" aria-busy="true">Loading the planner comparison…</section>${publicData}`;
  const panel = root.querySelector('.dp-evaluation');
  loadHybrid(root.querySelector('.dp-hybrid'), signal);
  loadRuleStudy(root.querySelector('.dp-rule'), signal);
  showConnection(indicator, 'Loading checks');
  const reports = [
    ...(base ? [[base + '/v1/evaluations/latest', 'API report']] : []),
    ['./analyst-evaluation.json', 'Static report'],
  ];
  for (const [url, source] of reports) {
    try {
      const report = await readJSON(url, {signal, timeout: 6000});
      if (signal.aborted) return;
      panel.innerHTML = evaluationMarkup(report, source);
      panel.removeAttribute('aria-busy');
      wireReport(panel);
      showConnection(indicator, source, source === 'Static report');
      const link = document.createElement('a');
      link.textContent = 'Open evaluation JSON ↗';
      link.href = url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      panel.append(link);
      return;
    } catch {
      if (signal.aborted) return;
    }
  }
  showConnection(indicator, 'No report', true);
  panel.removeAttribute('aria-busy');
  panel.innerHTML =
    '<p>The evaluation report could not be loaded.</p><button class="button" type="button">Retry</button>';
  panel.querySelector('button').onclick = () => mount(root, {indicator, base, config, signal});
}
