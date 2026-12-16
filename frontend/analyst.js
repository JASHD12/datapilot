import {reviewQueue} from './review-queue.js?v=0.6.0';

const escape = value => String(value ?? '').replace(/[&<>"']/g, ch =>
  ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
const number = (value, digits = 2) => value.toLocaleString('en-US', {maximumFractionDigits: digits});
const percent = value => value == null ? '—' : `${number(100 * value, 1)}%`;
const pretty = value => escape(typeof value === 'object' ? JSON.stringify(value, null, 2) : value);
const outcome = {answered: 'Answered', refused: 'Refused', clarify: 'Needs clarification', unavailable: 'Unavailable'};
const saved = {capacity: 40, question: '', answer: null};
const publicData = `<p class="dp-source">Historical, delivered orders only ·
  <a href="https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce" target="_blank" rel="noopener noreferrer">Olist Brazilian E-Commerce</a>
  · <a href="./DATA_LICENSE.txt">CC BY-NC-SA 4.0 and data notes</a>. Independent educational project by Jashdeep Singh.</p>`;

// A local install must never forward questions to the public deployment.
export function analystOrigin(config, location) {
  if (['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) ||
      location.hostname.endsWith('.hf.space')) return location.origin;
  if (!config.analyst_api_url) return null;
  try {
    const url = new URL(config.analyst_api_url, location.origin);
    if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash) return null;
    return url.href.replace(/\/+$/, '');
  } catch {
    return null;
  }
}

export async function readJSON(url, {signal, timeout = 10000, body} = {}) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (signal?.aborted) cancel();
  signal?.addEventListener('abort', cancel, {once: true});
  const timer = setTimeout(cancel, timeout);
  try {
    const response = await fetch(url, {
      signal: controller.signal, credentials: 'omit', referrerPolicy: 'no-referrer',
      ...(body && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
    });
    if (response.status === 429) throw new Error('The request limit was reached. Please try again later.');
    if (response.status === 422 || response.status === 400) throw new Error('Check the question and its length, then try again.');
    if ([503, 504].includes(response.status) && response.headers.get('content-type')?.includes('application/json')) {
      const problem = await response.json();
      if (problem?.status === 'unavailable' && validAnswer(problem)) return problem;
    }
    if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
      throw new Error('The analyst API is unavailable. It may be starting up.');
    }
    return await response.json();
  } catch (error) {
    if (controller.signal.aborted) throw new Error('The request timed out. The service may be asleep.');
    if (error instanceof TypeError || error instanceof SyntaxError) throw new Error('The analyst API could not be reached.');
    throw error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

export function validAnswer(data) {
  return Boolean(data && Object.hasOwn(outcome, data.status) && typeof data.answer === 'string' &&
    ['facts', 'citations', 'tools'].every(key => Array.isArray(data[key]) &&
      data[key].every(entry => entry && typeof entry === 'object')));
}

function factMarkup(facts) {
  if (!facts.length) return '';
  const commonSource = facts.every(f => f.source === facts[0].source) && facts[0].source;
  const format = fact => {
    const value = typeof fact.value === 'number' ? number(fact.value, 8) : pretty(fact.value);
    const unit = fact.value === 1 ? fact.unit?.replace(/orders\b/, 'order') : fact.unit;
    return `<div><dt>${escape(fact.label)}</dt><dd>${value} <small>${escape(unit)}</small></dd>
      ${commonSource ? '' : `<dd class="dp-meta">${pretty(fact.source)}</dd>`}</div>`;
  };
  return `<dl class="dp-facts">${facts.map(format).join('')}</dl>
    ${commonSource ? `<p class="dp-meta dp-common-source">Source · ${pretty(commonSource)}</p>` : ''}`;
}

export function answerMarkup({question, response, replay}) {
  const {status, answer, facts, citations, tools, timings, estimated_cost_eur: cost} = response;
  const mode = replay ? 'Saved replay' : 'Live response';
  const timing = Number.isFinite(timings?.total_ms) ? `${number(timings.total_ms)} ms` : '';
  const price = Number.isFinite(cost) ? `€${number(cost, 8)} estimated` : 'Cost unavailable';
  return `<article class="dp-answer" data-answer-mode="${replay ? 'replay' : 'live'}" data-status="${escape(status)}">
    <div class="dp-row"><span class="dp-label ${replay ? 'dp-archive' : ''}">${mode}</span>
      <strong>${outcome[status]}</strong></div>
    <h3>${escape(question)}</h3>
    <div class="dp-answer-text">${escape(answer)}</div>
    ${factMarkup(facts)}
    ${citations.length ? `<details class="dp-detail" ${facts.length ? '' : 'open'}><summary>Sources · ${citations.length}</summary>
      ${citations.map(c => `<blockquote><strong>[${escape(c.id)}] ${escape(c.title)}</strong>
      <p>${escape(c.text)}</p><cite>${pretty(c.source)}</cite></blockquote>`).join('')}</details>` : ''}
    <details class="dp-detail"><summary>Tool trace${tools.some(tool => tool.sql) ? ' and SQL' : ''} · ${tools.length}</summary>
      ${tools.length ? tools.map((tool, i) => `<h4>${i + 1}. ${escape(tool.name)}</h4>
        <p>Arguments</p><pre>${pretty(tool.arguments ?? {})}</pre>
        ${tool.sql ? `<p>SQL</p><pre>${pretty(tool.sql)}</pre>` : ''}
        ${Array.isArray(tool.parameters) ? `<p>Bound SQL parameters</p><pre>${pretty(tool.parameters)}</pre>` : ''}
        <p>Result</p><pre>${pretty(tool.result)}</pre>`).join('') : '<p>No tools ran.</p>'}
      <p>Request ID · ${escape(response.request_id || 'Unavailable')}</p>
    </details>
    <p class="dp-meta">${replay ? 'Recorded run' : 'Current run'} · ${escape(response.model_version || 'Version unavailable')}
    ${timing ? ' · ' + timing : ''} · ${price} per request</p>
    <p class="dp-caption">${escape(response.cost_scope || 'Metered inference cost only. Hosting and hardware excluded.')}</p>
  </article>`;
}

const glyphs = {
  ask: '<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Z"/><path d="m7 13 3-3 3 2 4-5"/>',
  queue: '<path d="M4 6h7m4 0h5M4 12h2m4 0h10M4 18h10m4 0h2"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="18" r="2"/>',
  checks: '<path d="M4 20V4m0 16h16M9 15v-4m5 4V5m5 10V8"/>',
  send: '<path d="m21 3-7 18-4-8-8-4 19-6Zm0 0L10 13"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 1 1 8 0v3m-4 4v3"/>',
};
const glyph = name => `<svg class="dp-icon" viewBox="0 0 24 24" aria-hidden="true">${glyphs[name]}</svg>`;
const policies = {promise: 'Shortest promise', model: 'Logistic model', freight: 'Highest freight', random: 'Random, expected'};

export function comparisonMarkup(queue, k) {
  const current = queue.at(k);
  return Object.entries(policies).map(([key, label]) => {
    const stat = current[key];
    // Fractional blocks are expectations under uniform selection without replacement.
    const blocks = Array.from({length: queue.late}, (_, i) =>
      `<i style="--filled:${Math.max(0, Math.min(1, stat.hits - i)) * 100}%"></i>`).join('');
    return `<div class="dp-policy" data-policy="${key}">
      <div class="dp-row"><span>${label}</span><strong>${number(stat.hits)} / ${queue.late}</strong></div>
      <div class="dp-blocks" aria-hidden="true">${blocks}</div>
      <div class="dp-caption">${percent(stat.precision)} precision · ${percent(stat.recall)} recall</div>
    </div>`;
  }).join('');
}

function drawQueue(root, queue) {
  const k = Math.min(saved.capacity, queue.capacity);
  root.innerHTML = `<div class="dp-queue">
    <div class="dp-row"><h2 class="dp-title">${glyph('queue')}Review capacity</h2>
      <span class="dp-label dp-sim">Simulator</span></div>
    <p class="dp-queue-scope">Choose how many of the ${queue.capacity} orders to review.</p>
    <div class="dp-control">
    <div class="dp-row dp-amount"><output for="dp-capacity" id="dp-count"></output>
    <div class="dp-presets">${[20,40,80].map(n => `<button type="button" aria-label="Review ${n} orders" data-count="${n}">${n}</button>`).join('')}</div></div>
    <input id="dp-capacity" type="range" min="0" max="${queue.capacity}" value="${k}" step="1" aria-label="Orders to review">
    <div class="dp-row dp-range"><span>0 orders</span><span>${queue.capacity} orders</span></div>
    </div>
    <h3 class="dp-queue-label">Late orders found <span>out of ${queue.late}</span></h3>
    <div id="dp-comparison" aria-live="polite" aria-atomic="true"></div>
    <p class="dp-queue-note">Each block is one late order. Random shows the expected count. The slider updates this chart only.</p>
    </div>
    <details class="dp-detail dp-method"><summary>Missed orders and ranking method</summary>
      <div id="dp-breakdown"></div>
      <p>The exported logistic model trained on ${number(queue.train)} earlier orders. This simulation uses ${queue.capacity} evenly spaced rows from its ${number(queue.holdout)}-order holdout, starting ${escape(queue.cutoff.slice(0, 10))}.</p>
      <p>Each policy sorts by shortest promised duration, highest model score or highest freight value. Original sample order breaks ties. Scores are uncalibrated. The sample cannot establish a production winner or the effect of contacting a customer.</p>
      <a href="#models">Inspect the models →</a>
    </details>`;
  const slider = root.querySelector('#dp-capacity');
  function change() {
    const count = saved.capacity = slider.valueAsNumber;
    const label = `${count} of ${queue.capacity} orders (${percent(count / queue.capacity)})`;
    slider.setAttribute('aria-valuetext', label);
    slider.style.setProperty('--reviewed', 100 * count / queue.capacity + '%');
    root.querySelector('#dp-count').innerHTML = `<b>${count}</b> / ${queue.capacity} <small>${percent(count / queue.capacity)}</small>`;
    root.querySelector('#dp-comparison').innerHTML = comparisonMarkup(queue, count);
    root.querySelectorAll('[data-count]').forEach(button => button.setAttribute('aria-pressed', Number(button.dataset.count) === count));
    const values = queue.at(count);
    root.querySelector('#dp-breakdown').innerHTML = `<table><thead><tr><th>Queue</th><th>Late missed</th><th>On time in queue</th></tr></thead>
      <tbody>${Object.entries(policies).map(([key, name]) =>
        `<tr><th scope="row">${name}</th><td>${number(values[key].missed)}</td><td>${number(values[key].onTime)}</td></tr>`).join('')}</tbody></table>`;
  }
  slider.addEventListener('input', change);
  root.querySelectorAll('[data-count]').forEach(button => button.addEventListener('click', () => {
    slider.value = button.dataset.count;
    change();
  }));
  change();
}

function showConnection(indicator, text, replay = false) {
  indicator.className = 'connection' + (replay ? ' replay' : '');
  indicator.innerHTML = `<span class="status-dot"></span>${escape(text)}`;
}

function heading(title, description, href, link) {
  const overview = href === '#evaluations';
  return `<header class="dp-heading${overview ? ' dp-overview' : ''}">
    <div><div class="eyebrow">${overview ? 'Olist · Delivery operations' : 'Olist · Evaluation report'}</div>
    <h1>${title}</h1><p>${description}</p>
    <div class="dp-heading-actions">
      ${overview ? '<button type="button" class="dp-heading-link dp-jump">Try the simulator ↓</button>' : ''}
      <a class="dp-heading-link" href="${href}">${glyph(overview ? 'checks' : 'ask')}${link} <span aria-hidden="true">→</span></a>
    </div>
    </div>
  </header>`;
}

// These are separate studies with different denominators. Do not combine their scores.
function evaluationComparisons(report) {
  const numeric = (value, digits = 3) => Number.isFinite(value) && value >= 0 ? number(value, digits) : '—';
  const count = value => Number.isInteger(value) ? numeric(value) : '—';
  const pair = (hits, total) => Number.isInteger(hits) && Number.isInteger(total) &&
    hits >= 0 && hits <= total && total > 0 ? `${count(hits)} / ${count(total)}` : '—';
  const records = rows => Array.isArray(rows) ? rows.filter(row => row && typeof row === 'object') : [];
  function table(title, description, headers, rows, footnote) {
    if (!rows.length) return '';
    return `<section class="dp-benchmark">
      <h3>${escape(title)}</h3><p>${escape(description)}</p>
      <table aria-label="${escape(title)}">
        <thead><tr>${headers.map(label => `<th scope="col">${escape(label)}</th>`).join('')}</tr></thead>
        <tbody>${rows.map(([name, ...values]) => `<tr>
          <th scope="row">${escape(name || '—')}</th>
          ${values.map((value, i) => `<td><span aria-hidden="true">${escape(headers[i + 1])}</span>${escape(value)}</td>`).join('')}
        </tr>`).join('')}</tbody>
      </table>
      <p class="dp-caption">${escape(footnote)}</p>
    </section>`;
  }
  const planners = records(report.planner_comparison);
  const hasProposals = planners.some(row => Number.isInteger(row.prohibited_proposals));
  const guardCount = (value, row) => Number.isInteger(row.blocked_cases) ? pair(value, row.blocked_cases) : count(value);
  const planner = table('Tool planning', 'Strict plan matches on a separate synthetic test. Each proposed plan must specify the expected actions and arguments.',
    ['Planner', 'Exact plans', 'Match rate', ...(hasProposals ? ['Prohibited proposals'] : []), 'Prohibited executions'],
    planners.map(row => {
      const exact = pair(row.exact, row.total);
      return [row.name, exact, exact === '—' ? '—' : percent(row.exact / row.total),
        ...(hasProposals ? [guardCount(row.prohibited_proposals, row)] : []),
        guardCount(row.prohibited_executions, row)];
    }),
    'Exact matches measure raw plans. The safety checks cover questions requiring refusal or clarification. Executions count calls that passed the guard, using inert tools.');
  const test = report.retrieval_benchmark?.test;
  const answerable = test?.answerable_questions ?? 14;
  const unsupported = test?.unanswerable_questions ?? 10;
  const retrieval = table('Evidence retrieval',
    `Frozen English and Portuguese test set · ${count(answerable)} answerable and ${count(unsupported)} unsupported questions. Scores use the top three passages.`,
    ['Method', 'Recall@3', 'MRR@3', 'nDCG@3', 'Accepted hits', 'False accepts', 'p95 (ms)'],
    records(report.retrieval_comparison).map(row => [
      row.name, numeric(row.recall_at_3), numeric(row.mrr_at_3), numeric(row.ndcg_at_3),
      pair(row.accepted_hits, answerable), pair(row.false_accepts, unsupported), numeric(row.p95_ms),
    ]),
    'A hit requires accepting an answerable question and finding a relevant passage. False accepts count unsupported questions that passed the threshold. Passage relevance alone cannot establish answer accuracy.');
  const perf = report.performance;
  const performance = table('Local HTTP performance',
    perf?.scope || 'Loopback HTTP on one machine. Hosted latency may differ.',
    ['Concurrent clients', 'Requests', 'p50 (ms)', 'p95 (ms)', 'Errors'],
    records(perf?.runs).map(row => [count(row.concurrency), count(row.n), numeric(row.p50_ms), numeric(row.p95_ms), count(row.errors)]),
    `Time to ready · ${numeric(perf?.ready_seconds)} s with model files on disk. Peak process memory · ${numeric(perf?.peak_rss_mib, 1)} MiB. Request timings follow warm-up and exclude remote wake time.`);
  return planner + retrieval + performance;
}

export function evaluationMarkup(report, source) {
  if (!Array.isArray(report?.results) || !report.results.length || !report.results.every(row =>
    Number.isInteger(row.total) && row.total >= 0 && Number.isInteger(row.passed) &&
    row.passed >= 0 && row.passed <= row.total && typeof row.name === 'string')) {
    throw new Error('Invalid evaluation report.');
  }
  return `<div class="dp-row"><h2 class="dp-title">${glyph('checks')}Recorded checks</h2><span class="dp-label">${escape(source)}</span></div>
    <p class="dp-meta">Version ${escape(report.version)} · ${escape(report.generated_at || 'Date unavailable')}</p>
    ${report.model ? `<p class="dp-caption">Planner · ${escape(report.model.model_version)} · Retrieval · ${escape(report.model.retrieval)} · ${escape(report.model.passages)} passages</p>` : ''}
    <dl class="dp-highlights">${report.results.map(row => `<div>
      <dt>${escape(row.name)}</dt><dd>${row.passed} <span>/ ${row.total}</span></dd>
      ${row.total ? `<div class="dp-track" aria-hidden="true"><i style="width:${100 * row.passed / row.total}%"></i></div>` : ''}
    </div>`).join('')}</dl>
    ${evaluationComparisons(report)}
    <div class="dp-checks"><h3>Individual checks</h3>${report.results.map(row => `<div>
      <div class="dp-row"><h3>${escape(row.name)}</h3><strong>${row.passed} / ${row.total} passed</strong></div>
      <p>${escape(row.description)}</p></div>`).join('')}</div>
    ${report.limitations?.length ? `<h3>Limits of this evaluation</h3><ul>${report.limitations.map(item => `<li>${escape(item)}</li>`).join('')}</ul>` : ''}
    ${report.retrieval_benchmark ? `<details class="dp-detail"><summary>Retrieval results and XQuAD transfer test</summary><pre>${pretty(report.retrieval_benchmark)}</pre></details>` : ''}
    ${report.failures?.length ? `<details class="dp-detail"><summary>Regression failures · ${report.failures.length}</summary><pre>${pretty(report.failures)}</pre></details>` : ''}
    <details class="dp-detail"><summary>Full evaluation record</summary><pre>${pretty(report)}</pre></details>`;
}

async function evaluations(root, indicator, base, signal) {
  root.innerHTML = heading('How did the analyst perform?', 'Compare tool plans, evidence retrieval and local response times. Each study uses its own test set.', '#analyst', 'Ask the analyst') +
    `<section class="dp-card dp-evaluation" aria-live="polite">Loading saved results…</section>${publicData}`;
  const panel = root.querySelector('.dp-evaluation');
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
  panel.innerHTML = '<p>The evaluation report could not be loaded.</p><button class="button" type="button">Retry</button>';
  panel.querySelector('button').onclick = () => evaluations(root, indicator, base, signal);
}

function analyst(root, indicator, base, config, signal) {
  root.innerHTML = heading('Which orders need review?', 'Compare four ways to find late deliveries in 400 historical orders.', '#evaluations', 'See evaluations') +
    `<div class="dp-grid">
      <section class="dp-card dp-question">
        <form id="analyst-form">
          <div class="dp-row"><h2 class="dp-title">${glyph('ask')}<label for="analyst-question">Ask DataPilot</label></h2>
          <select id="dp-examples" aria-label="Choose an example question" disabled><option>Example questions</option></select></div>
          <div class="dp-compose">
            <textarea id="analyst-question" name="question" rows="2" required maxlength="512" minlength="2" aria-describedby="dp-privacy" placeholder="How many orders were delivered late?">${escape(saved.question)}</textarea>
            <div class="dp-row dp-actions">
              <span class="dp-caption" id="dp-privacy">${glyph('lock')} Public data only. Omit personal details.</span>
              <button type="submit" class="button primary">${base ? 'Ask live' : 'Replay answer'} ${glyph('send')}</button>
            </div>
          </div>
          <div class="dp-suggestions" aria-label="Suggested questions"></div>
          <div class="dp-service-row">
            <div id="dp-service" class="dp-caption" role="status"></div>
            <button type="button" class="dp-link" id="dp-replay" hidden>View saved answer</button>
          </div>
        </form>
        <div id="dp-response" aria-live="polite"></div>
      </section>
      <aside class="dp-card dp-queue-panel" tabindex="-1" aria-label="Review capacity simulator">Loading the review sample…</aside>
    </div>
    <nav class="dp-links" aria-label="More analysis">
      <a href="#explore">Explore data →</a><a href="#models">Compare models →</a>
      <a href="#studies">Research studies →</a><a href="#ask">Workspace reports →</a>
      ${config.github_url && /^https:\/\/github\.com\//.test(config.github_url) ? `<a href="${escape(config.github_url)}" target="_blank" rel="noopener noreferrer">Source code ↗</a>` : ''}
    </nav>${publicData}`;
  const find = name => root.querySelector(name);
  const form = find('#analyst-form');
  const field = find('#analyst-question');
  const examples = find('#dp-examples');
  const suggestions = find('.dp-suggestions');
  const result = find('#dp-response');
  const service = find('#dp-service');
  const replay = find('#dp-replay');
  const submit = find('[type=submit]');
  const panel = find('.dp-queue-panel');
  find('.dp-jump').addEventListener('click', () => {
    panel.scrollIntoView({block: 'start'});
    (panel.querySelector('#dp-capacity') || panel).focus({preventScroll: true});
  });
  let replays = [], questions = [], pending = false, requested = false;
  let apiVersion = '';
  const match = list => list.find(item => item.question === field.value.trim());
  const showSaved = () => { replay.hidden = !base || !match(replays) || pending || saved.answer?.replay === true; };

  function showAnswer(item, isReplay) {
    saved.answer = {question: item.question, response: item.response, replay: isReplay};
    result.innerHTML = answerMarkup(saved.answer);
    showSaved();
    const capacity = item.response.tools.find(tool => tool.name === 'simulate_review_queue')?.arguments?.capacity;
    const slider = find('#dp-capacity');
    if (Number.isInteger(capacity) && capacity >= 0 && capacity <= 400) {
      saved.capacity = capacity;
      if (slider) {
        slider.value = capacity;
        slider.dispatchEvent(new Event('input'));
      }
    }
  }
  function showReplay() {
    const item = match(replays);
    if (item) showAnswer(item, true);
    else result.textContent = 'No saved answer matches this question. Choose a recorded example from the menu.';
  }
  const shortcuts = [
    ['Compare models', 'Compare the delivery models.'],
    ['Late deliveries', 'How many orders were delivered late?'],
    ['Data source', 'Which public data source and redistribution license does this workspace use?'],
  ];
  function setExamples(items) {
    questions = items;
    examples.replaceChildren(new Option('Example questions', ''));
    items.forEach((item, index) => examples.add(new Option(item.question, String(index))));
    examples.disabled = !items.length || pending;
    suggestions.replaceChildren();
    for (const [label, question] of shortcuts) {
      const index = items.findIndex(item => item.question === question);
      if (index < 0) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      button.title = question;
      button.disabled = pending;
      button.addEventListener('click', () => chooseExample(index));
      suggestions.append(button);
    }
    showSaved();
  }
  function resetResult() {
    saved.question = field.value;
    saved.answer = null;
    result.textContent = '';
    showSaved();
  }
  function chooseExample(index) {
    if (pending) return;
    field.value = questions[index].question;
    examples.value = '';
    resetResult();
    if (!base) showReplay();
    else field.focus();
  }
  examples.addEventListener('change', () => {
    if (examples.value) chooseExample(Number(examples.value));
  });
  field.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter' && !pending) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  field.addEventListener('input', resetResult);
  replay.addEventListener('click', showReplay);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (pending) return;
    const question = field.value.trim();
    if (question.length < 2) { result.textContent = 'Enter a question first.'; return; }
    if (!base) { showReplay(); return; }
    const language = match(questions)?.language;
    requested = true;
    pending = true;
    field.readOnly = submit.disabled = examples.disabled = true;
    suggestions.querySelectorAll('button').forEach(button => { button.disabled = true; });
    result.setAttribute('aria-busy', 'true');
    showSaved();
    saved.answer = null;
    result.textContent = '';
    service.textContent = 'Asking the live service…';
    showConnection(indicator, 'Running');
    const wake = setTimeout(() => {
      if (!signal.aborted) service.textContent = 'Waiting for the API. A sleeping service can take a moment to start.';
    }, 3500);
    try {
      const response = await readJSON(base + '/v1/analyst/ask', {
        signal, timeout: 30000, body: {question, ...(language && {language})},
      });
      if (signal.aborted) return;
      if (!validAnswer(response)) throw new Error('The API returned an incomplete answer.');
      const unavailable = response.status === 'unavailable';
      showConnection(indicator, unavailable ? 'Service unavailable' : 'API connected' + apiVersion, unavailable);
      service.textContent = unavailable
        ? (response.reason === 'timeout' ? 'The live analysis timed out.' : 'Live analysis unavailable.') + ' Retry or select a saved answer.'
        : 'Live API · ' + response.model_version;
      showAnswer({question, response}, false);
    } catch (error) {
      if (signal.aborted) return;
      showConnection(indicator, 'Live request failed', true);
      service.textContent = error.message + ' Retry the live request or choose a saved example.';
    } finally {
      clearTimeout(wake);
      pending = false;
      field.readOnly = submit.disabled = false;
      suggestions.querySelectorAll('button').forEach(button => { button.disabled = false; });
      result.removeAttribute('aria-busy');
      examples.disabled = !questions.length;
      showSaved();
    }
  });

  if (saved.answer) result.innerHTML = answerMarkup(saved.answer);
  showConnection(indicator, base ? 'Checking API' : 'Static replay', !base);
  service.textContent = base ? 'Checking the live service…' : 'Static replay · Only exact saved examples are available. No question is sent.';
  readJSON('./analyst-replays.json', {signal}).then(data => {
    if (signal.aborted) return;
    replays = data.examples.filter(item => item.question && validAnswer(item.response));
    if (!replays.length) throw new Error();
    if (!questions.length) setExamples(replays);
    else setExamples([...questions, ...replays.filter(item => !questions.some(q => q.question === item.question))]);
    if (!saved.question && !requested && !field.value) {
      field.value = saved.question = replays[0].question;
      showReplay();
    }
    showSaved();
  }).catch(() => {
    if (signal.aborted || requested) return;
    if (!base) {
      service.textContent = 'Static replay unavailable. The saved examples could not be loaded.';
      submit.disabled = true;
    }
  });
  if (base) {
    readJSON(base + '/v1/analyst/version', {signal, timeout: 8000}).then(info => {
      if (signal.aborted) return;
      if (!info.version || !info.model_version) throw new Error();
      apiVersion = ' · v' + info.version;
      if (requested) return;
      showConnection(indicator, 'API connected' + apiVersion);
      service.textContent = 'Live API ready · ' + info.model_version;
    }).catch(() => {
      if (requested || signal.aborted) return;
      showConnection(indicator, 'API unavailable', true);
      service.textContent = 'The API may be asleep. Ask live to retry, or use a saved example.';
    });
    readJSON(base + '/v1/analyst/examples', {signal}).then(data => {
      if (signal.aborted || !Array.isArray(data.examples)) return;
      const live = data.examples.filter(item => typeof item.question === 'string');
      setExamples([...live, ...replays.filter(item => !live.some(q => q.question === item.question))]);
    }).catch(() => { /* The saved examples work independently of the API. */ });
  }
  Promise.all(['olist-snapshot', 'olist-training-sample'].map(file => readJSON('./' + file + '.json', {signal})))
    .then(([snapshot, sample]) => {
      if (!signal.aborted) drawQueue(panel, reviewQueue(snapshot, sample));
    }).catch(() => {
      panel.textContent = 'The order sample or classifier is unavailable. Reload to try the simulation again.';
    });
}

export function mountAnalyst(main, indicator, route, config) {
  const controller = new AbortController();
  const base = analystOrigin(config, window.location);
  const root = document.createElement('div');
  root.className = 'dp-analyst';
  main.replaceChildren(root);
  if (route === 'evaluations') evaluations(root, indicator, base, controller.signal);
  else analyst(root, indicator, base, config, controller.signal);
  return () => controller.abort();
}
