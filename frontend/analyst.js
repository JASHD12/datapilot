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
    ${facts.length ? `<dl class="dp-facts">${facts.map(fact => `<div>
      <dt>${escape(fact.label)}</dt><dd>${pretty(fact.value)} <small>${escape(fact.unit)}</small></dd>
      <dd class="dp-meta">${pretty(fact.source)}</dd></div>`).join('')}</dl>` : ''}
    ${citations.length ? `<details class="dp-detail" open><summary>Sources · ${citations.length}</summary>
      ${citations.map(c => `<blockquote><strong>[${escape(c.id)}] ${escape(c.title)}</strong>
      <p>${escape(c.text)}</p><cite>${pretty(c.source)}</cite></blockquote>`).join('')}</details>` : ''}
    <details class="dp-detail"><summary>Tool trace${tools.some(tool => tool.sql) ? ' and SQL' : ''} · ${tools.length}</summary>
      ${tools.length ? tools.map((tool, i) => `<h4>${i + 1}. ${escape(tool.name)}</h4>
        <p>Arguments</p><pre>${pretty(tool.arguments ?? {})}</pre>
        ${tool.sql ? `<p>SQL</p><pre>${pretty(tool.sql)}</pre>` : ''}
        <p>Result</p><pre>${pretty(tool.result)}</pre>`).join('') : '<p>No tools ran.</p>'}
      <p>Request ID · ${escape(response.request_id || 'Unavailable')}</p>
    </details>
    <p class="dp-meta">${replay ? 'Recorded run' : 'Current run'} · ${escape(response.model_version || 'Version unavailable')}
    ${timing ? ' · ' + timing : ''} · ${price}</p>
  </article>`;
}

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
    <div class="dp-row"><h2>Review capacity</h2><span class="dp-label">Browser simulation</span></div>
    <p class="dp-queue-scope">${queue.late} of ${queue.capacity} sampled orders were late. How many would each queue have flagged for review?</p>
    <div class="dp-row dp-amount"><output for="dp-capacity" id="dp-count"></output>
    <div class="dp-presets">${[20,40,80].map(n => `<button type="button" aria-label="Review ${n} orders" data-count="${n}">${n}</button>`).join('')}</div></div>
    <input id="dp-capacity" type="range" min="0" max="${queue.capacity}" value="${k}" step="1" aria-label="Orders to review">
    <div class="dp-row dp-range"><span>None</span><span>All ${queue.capacity}</span></div>
    <div class="dp-queue-label">Late orders found</div>
    <div id="dp-comparison" aria-live="polite" aria-atomic="true"></div>
    <p class="dp-queue-note">Each block is one late order. Random shows the expected count across uniformly sampled queues.</p>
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
    root.querySelector('#dp-count').innerHTML = `<b>${count}</b> of ${queue.capacity} · ${percent(count / queue.capacity)}`;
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
  return `<header class="dp-heading">
    <div><div class="eyebrow">Olist · Delivery operations</div><h1>${title}</h1><p>${description}</p></div>
    <a class="button" href="${href}">${link} <span aria-hidden="true">→</span></a>
  </header>`;
}

export function evaluationMarkup(report, source) {
  if (!Array.isArray(report?.results) || !report.results.length || !report.results.every(row =>
    Number.isInteger(row.total) && row.total >= 0 && Number.isInteger(row.passed) &&
    row.passed >= 0 && row.passed <= row.total && typeof row.name === 'string')) {
    throw new Error('Invalid evaluation report.');
  }
  return `<div class="dp-row"><h2>Recorded checks</h2><span class="dp-label">${escape(source)}</span></div>
    <p class="dp-meta">Version ${escape(report.version)} · ${escape(report.generated_at || 'Date unavailable')}</p>
    <div class="dp-checks">${report.results.map(row => `<div>
      <div class="dp-row"><h3>${escape(row.name)}</h3><strong>${row.passed} / ${row.total} passed</strong></div>
      ${row.total ? `<meter min="0" max="${row.total}" value="${row.passed}" aria-label="${escape(row.name)}"></meter>` : ''}
      <p>${escape(row.description)}</p></div>`).join('')}</div>
    ${report.limitations?.length ? `<h3>Limits of this evaluation</h3><ul>${report.limitations.map(item => `<li>${escape(item)}</li>`).join('')}</ul>` : ''}
    <details class="dp-detail"><summary>Full evaluation record</summary><pre>${pretty(report)}</pre></details>`;
}

async function evaluations(root, indicator, base, signal) {
  root.innerHTML = heading('How did the analyst perform?', 'Inspect the recorded checks, their scope and the underlying results.', '#analyst', 'Ask the analyst') +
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
  root.innerHTML = heading('Which orders should we review first?', 'Ask about late deliveries, inspect the evidence and compare review queues at the same capacity.', '#evaluations', 'See evaluations') +
    `<div class="dp-grid">
      <section class="dp-card dp-question">
        <form id="analyst-form">
          <div class="dp-row"><h2><label for="analyst-question">Ask DataPilot</label></h2>
          <select id="dp-examples" aria-label="Choose an example question" disabled><option>Example questions</option></select></div>
          <textarea id="analyst-question" name="question" rows="2" required maxlength="500" minlength="2" placeholder="How many orders were delivered late?">${escape(saved.question)}</textarea>
          <div class="dp-row dp-actions">
            <span class="dp-caption">Public Olist data only. Keep personal information out of questions.</span>
            <button type="submit" class="button primary">${base ? 'Ask live' : 'Replay answer'} <span aria-hidden="true">↗</span></button>
          </div>
          <div id="dp-service" class="dp-caption" role="status"></div>
          <button type="button" class="dp-link" id="dp-replay" hidden>View saved answer</button>
        </form>
        <div id="dp-response" aria-live="polite"></div>
      </section>
      <aside class="dp-card dp-queue-panel" aria-label="Review capacity simulator">Loading the review sample…</aside>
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
  const result = find('#dp-response');
  const service = find('#dp-service');
  const replay = find('#dp-replay');
  const submit = find('[type=submit]');
  const panel = find('.dp-queue-panel');
  let replays = [], questions = [], pending = false, requested = false;
  const match = list => list.find(item => item.question === field.value.trim());
  const showSaved = () => { replay.hidden = !base || !match(replays) || pending; };

  function showAnswer(item, isReplay) {
    saved.answer = {question: item.question, response: item.response, replay: isReplay};
    result.innerHTML = answerMarkup(saved.answer);
  }
  function showReplay() {
    const item = match(replays);
    if (item) showAnswer(item, true);
    else result.textContent = 'No saved answer matches this question. Choose a recorded example from the menu.';
  }
  function setExamples(items) {
    questions = items;
    examples.replaceChildren(new Option('Example questions', ''));
    items.forEach((item, index) => examples.add(new Option(item.question, String(index))));
    examples.disabled = !items.length || pending;
    showSaved();
  }
  function resetResult() {
    saved.question = field.value;
    saved.answer = null;
    result.textContent = '';
    showSaved();
  }
  examples.addEventListener('change', () => {
    if (!examples.value) return;
    field.value = questions[Number(examples.value)].question;
    examples.value = '';
    resetResult();
    if (!base) showReplay();
    else field.focus();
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
      showConnection(indicator, unavailable ? 'Service unavailable' : 'API connected', unavailable);
      service.textContent = unavailable ? 'Live analysis unavailable. Retry or select a saved answer.' : 'Live API · ' + response.model_version;
      showAnswer({question, response}, false);
    } catch (error) {
      if (signal.aborted) return;
      showConnection(indicator, 'Live request failed', true);
      service.textContent = error.message + ' Retry the live request or choose a saved example.';
    } finally {
      clearTimeout(wake);
      pending = false;
      field.readOnly = submit.disabled = false;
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
      if (requested || signal.aborted) return;
      if (!info.version || !info.model_version) throw new Error();
      showConnection(indicator, 'API connected · v' + info.version);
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
