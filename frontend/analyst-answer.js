/** Markup for one answer: facts, tables, charts, evidence and the decision path. */
import {number, pretty} from './analyst-ui.js?v=0.10.0-5ea342dd';
import {outcome} from './api-client.js?v=0.10.0-5ea342dd';
import {PUBLIC_API, snippetMarkup} from './snippets.js?v=0.10.0-5ea342dd';
import {esc} from './ui.js?v=0.10.0-5ea342dd';

function factMarkup(facts) {
  if (!facts.length) return '';
  const commonSource = facts.every(f => f.source === facts[0].source) && facts[0].source;
  const format = fact => {
    const value = typeof fact.value === 'number' ? number(fact.value, 8) : pretty(fact.value);
    const unit = fact.value === 1 ? fact.unit?.replace(/orders\b/, 'order') : fact.unit;
    return `<div><dt>${esc(fact.label)}</dt><dd>${value} <small>${esc(unit)}</small></dd>
      ${commonSource ? '' : `<dd class="dp-meta">${pretty(fact.source)}</dd>`}</div>`;
  };
  return `<dl class="dp-facts">${facts.map(format).join('')}</dl>
    ${commonSource ? `<p class="dp-meta dp-common-source">Source · ${pretty(commonSource)}</p>` : ''}`;
}

const stageNames = {
  blocklist: 'Blocklist',
  rules: 'Rule planner',
  followup: 'Follow-up resolver',
  llm: 'LLM planner',
  sql_guard: 'SQL guard',
  plan_validation: 'Plan validation',
  budget: 'LLM budget',
  retrieval_threshold: 'Retrieval threshold',
};

const routeNames = {rules: 'Rules', followup: 'Follow-up', llm: 'Guarded LLM'};

const codeText = code => String(code || '').replaceAll('_', ' ');

/** The stage and its reason in a few words. */
export const decisionNames = decision =>
  decision ? `${stageNames[decision.stage] || 'Unknown stage'}: ${codeText(decision.code)}` : '—';

/** Which stage decided the outcome, and for a refusal, why. */
export function decisionMarkup(response) {
  const decision = response.decision;
  if (!decision || !Object.hasOwn(stageNames, decision.stage)) return '';
  const stage = stageNames[decision.stage];
  const route = Object.hasOwn(routeNames, response.route) ? routeNames[response.route] : '';
  const stopped = response.status === 'refused' || response.status === 'clarify';
  const tools = Array.isArray(response.tools) ? response.tools.length : 0;
  return `<p class="dp-decision" data-stage="${esc(decision.stage)}">
    <span class="dp-label">${stopped ? 'Stopped by' : 'Decided by'}</span>
    <strong>${esc(stage)}</strong> · ${esc(codeText(decision.code))}
    ${route ? ` · route ${esc(route)}` : ''}${
      stopped ? ` · ${tools ? tools + ' tool' + (tools === 1 ? '' : 's') + ' ran' : 'no tool ran'}` : ''
    }</p>`;
}

/** Supported questions that are close to a stopped one. Nothing runs until the visitor picks one. */
export function suggestionMarkup(response) {
  const list = Array.isArray(response.suggestions) ? response.suggestions.slice(0, 3) : [];
  if (!list.length) return '';
  return `<div class="dp-close" role="group" aria-label="Closest supported questions"><h4>Closest supported questions</h4>
    <div class="dp-suggestions">${list
      .map(({question}) => `<button type="button" data-suggest="${esc(question)}">${esc(question)}</button>`)
      .join('')}</div>
    <p class="dp-caption">Matched by meaning, so they may miss what you want. In a test, the right
      tool was among them for 7 of 8 stopped questions.</p></div>`;
}

/** Per-stage milliseconds as a small bar timeline. */
export function timelineMarkup(timings) {
  const stages = timings && typeof timings.stages === 'object' && timings.stages ? Object.entries(timings.stages) : [];
  const rows = [
    ...(Number.isFinite(timings?.queue_ms) && timings.queue_ms > 0 ? [['queue wait', timings.queue_ms]] : []),
    ...stages.filter(([, ms]) => Number.isFinite(ms) && ms >= 0),
  ];
  if (!rows.length) return '';
  const longest = Math.max(...rows.map(([, ms]) => ms), 0.001);
  return `<details class="dp-detail dp-timeline"><summary>Stage timings · ${rows.length}</summary>
    <ol>${rows
      .map(
        ([name, ms]) => `<li><span>${esc(String(name).replace(/^tool:/, '↳ '))}</span>
      <i style="--w:${Math.max(1, (100 * ms) / longest).toFixed(1)}%" aria-hidden="true"></i><b>${number(ms, 1)} ms</b></li>`,
      )
      .join('')}</ol>
    <p class="dp-caption">Server-side wall time per graph node and tool. Network and wake time are excluded.</p></details>`;
}

export function chartMarkup(table, chart) {
  if (!chart || !table || !Array.isArray(table.rows) || table.rows.length < 2) return '';
  const points = table.rows
    .map(row => [String(row[chart.x]), Number(row[chart.y])])
    .filter(([, y]) => Number.isFinite(y))
    .slice(0, chart.type === 'line' ? 200 : 40);
  if (points.length < 2) return '';
  const max = Math.max(...points.map(([, y]) => y), 0) || 1;
  const min = Math.min(0, ...points.map(([, y]) => y));
  const w = 560,
    h = 180,
    pad = 4,
    span = max - min || 1;
  const y = value => pad + (h - 2 * pad) * (1 - (value - min) / span);
  const step = (w - 2 * pad) / points.length;
  const label = `${esc(chart.y)} by ${esc(chart.x)}`;
  const marks =
    chart.type === 'line'
      ? `<polyline fill="none" stroke="currentColor" stroke-width="2" points="${points
          .map(([, v], i) => `${(pad + step * (i + 0.5)).toFixed(1)},${y(v).toFixed(1)}`)
          .join(' ')}"/>`
      : points
          .map(
            ([, v], i) =>
              `<rect x="${(pad + step * i + step * 0.15).toFixed(
                1,
              )}" width="${(step * 0.7).toFixed(1)}" y="${Math.min(y(v), y(0)).toFixed(1)}" height="${Math.abs(y(0) - y(v)).toFixed(1)}"/>`,
          )
          .join('');
  return `<figure class="dp-chart"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${marks}</svg>
    <figcaption>${label} · ${points.length} rows · ${esc(points[0][0])} … ${esc(points.at(-1)[0])}
      · axis from ${number(min)} to ${number(max)}</figcaption></figure>`;
}

export function tableMarkup(table) {
  if (!table || !Array.isArray(table.columns) || !Array.isArray(table.rows)) return '';
  const cell = value => (typeof value === 'number' ? number(value, 4) : esc(value));
  return `<div class="dp-table-wrap"><table class="dp-result-table">
    <thead><tr>${table.columns.map(c => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead>
    <tbody>${table.rows
      .slice(0, 50)
      .map(row => `<tr>${table.columns.map(c => `<td>${cell(row[c])}</td>`).join('')}</tr>`)
      .join('')}</tbody>
  </table></div>${table.rows.length > 50 ? `<p class="dp-caption">First 50 of ${table.rows.length} rows.</p>` : ''}`;
}

function insideMarkup(question, response) {
  const {tools, plan, status, decision, citations} = response;
  const name = Object.hasOwn(stageNames, decision?.stage) ? stageNames[decision.stage] : 'Decision';
  const sql = tools.filter(tool => tool.sql);
  const guarded = sql.some(tool => tool.name === 'query_aggregate_marts');
  const stopped = ['refused', 'clarify'].includes(status);
  const steps = [['Question', 'The analyst receives the question as text.', question]];
  if (stopped && !tools.length) {
    steps.push([
      name,
      `Stopped here. ${outcome[status]} · ${codeText(decision?.code)}. No tool ran.`,
      decision || status,
    ]);
    steps.push(['Response', 'The analyst returns its decision without a query.', response.answer]);
  } else if (tools.length) {
    steps.push(
      ['Intent', 'The planner selects actions and their arguments.', plan?.intents || tools.map(t => t.name)],
      [
        'Plan',
        plan
          ? 'The plan must fit the typed schema. A review capacity must be an integer from 0 to 400.'
          : 'This response includes tool arguments but no separate plan.',
        plan || tools.map(t => t.arguments),
      ],
      [
        sql.length ? 'SQL safety' : 'Tool input',
        guarded
          ? 'Only validated aggregate queries may reach DuckDB. The guard checks tables, query structure and row limits.'
          : sql.length
            ? 'A fixed query defines the operation. Each ? receives a value from the parameter list.'
            : 'The tool uses the recorded arguments directly. No SQL appears in this trace.',
        sql.length
          ? sql.map(t => `${t.sql}\n\nParameters   ${JSON.stringify(t.parameters || [])}`).join('\n\n')
          : tools.map(t => ({name: t.name, arguments: t.arguments})),
      ],
      [
        sql.length ? 'DuckDB' : 'Tool result',
        'The service returns the following tool results.',
        tools.map(t => ({tool: t.name, result: t.result})),
      ],
      [
        'Evidence',
        `${citations.length} source${
          citations.length === 1 ? '' : 's'
        } in the response. Inspect the sources below for the original evidence.`,
        [response.answer, ...citations.map(c => `[${c.id}] ${c.title} · ${c.source}`)].join('\n\n'),
      ],
    );
  } else {
    steps.push(['Response', 'No tool result is available for this request.', response.answer]);
  }
  const active = stopped ? 1 : sql.length ? 3 : 0;
  return `<section class="dp-inside" aria-label="Inside DataPilot">
    <div class="dp-row"><h3>Inside DataPilot</h3><span class="dp-caption">Select a step</span></div>
    <div class="dp-path">${steps
      .map(
        ([label], i) =>
          `<button type="button" aria-controls="dp-stage-${i}" data-step="${i}" aria-pressed="${i === active}"
            ${stopped && i === 1 ? 'data-stopped' : ''}><small>${i + 1}</small>${esc(label)}</button>`,
      )
      .join('')}</div>
    <div aria-live="polite">${steps
      .map(
        ([, summary, content], i) =>
          `<div id="dp-stage-${i}" class="dp-stage" ${i === active ? '' : 'hidden'}><p>${esc(summary)}</p>
      <pre tabindex="0">${pretty(content)}</pre></div>`,
      )
      .join('')}</div>
  </section>`;
}

export function queueCapacity(response) {
  return response?.tools.find(t => t.name === 'simulate_review_queue')?.arguments?.capacity;
}

/** @param {{question: string, response: import('./types.d.ts').Answer, replay?: boolean, request?: object, url?: string}} item */
export function answerMarkup({question, response, replay, request = {question}, url = PUBLIC_API + '/v1/analyst/ask'}) {
  const {status, answer, facts, citations, tools, timings, estimated_cost_eur: cost} = response;
  const mode = replay ? 'Saved replay' : 'Live response';
  const timing = Number.isFinite(timings?.total_ms) ? `${number(timings.total_ms)} ms` : '';
  const price = Number.isFinite(cost) ? `€${number(cost, 8)} estimated` : 'Cost unavailable';
  const canRate = !replay && status !== 'unavailable' && /^[A-Za-z0-9_-]{8,64}$/.test(response.request_id || '');
  return `<article class="dp-answer" data-answer-mode="${replay ? 'replay' : 'live'}" data-status="${esc(status)}">
    <div class="dp-row"><span class="dp-label ${replay ? 'dp-archive' : ''}">${mode}</span>
      <strong>${outcome[status]}</strong></div>
    <h3>${esc(question)}</h3>
    <p class="dp-pin" hidden></p>
    <div class="dp-answer-text">${esc(answer)}</div>
    ${decisionMarkup(response)}
    ${suggestionMarkup(response)}
    ${factMarkup(facts)}
    ${insideMarkup(question, response)}
    ${chartMarkup(response.table, response.chart)}${tableMarkup(response.table)}
    ${
      citations.length
        ? `<details class="dp-detail" ${facts.length ? '' : 'open'}><summary>Sources · ${citations.length}</summary>
      ${citations
        .map(
          c => `<blockquote><strong>[${esc(c.id)}] ${esc(c.title)}</strong>
      <p>${esc(c.text)}</p><cite>${pretty(c.source)}</cite></blockquote>`,
        )
        .join('')}</details>`
        : ''
    }
    <details class="dp-detail"><summary>Tool trace${tools.some(tool => tool.sql) ? ' and SQL' : ''} · ${tools.length}</summary>
      ${
        tools.length
          ? tools
              .map(
                (tool, i) => `<h4>${i + 1}. ${esc(tool.name)}</h4>
        <p>Arguments</p><pre>${pretty(tool.arguments ?? {})}</pre>
        ${tool.sql ? `<p>SQL</p><pre>${pretty(tool.sql)}</pre>` : ''}
        ${Array.isArray(tool.parameters) ? `<p>Bound SQL parameters</p><pre>${pretty(tool.parameters)}</pre>` : ''}
        <p>Result</p><pre>${pretty(tool.result)}</pre>`,
              )
              .join('')
          : '<p>No tools ran.</p>'
      }
      <p>Request ID · ${esc(response.request_id || 'Unavailable')}</p>
      ${
        /^[a-f0-9]{32}$/.test(response.trace_id || '')
          ? `<p>Trace ID · <button type="button" class="dp-link" data-trace="${esc(response.trace_id)}">Open trace</button></p>`
          : ''
      }
    </details>
    ${timelineMarkup(timings)}
    <div class="dp-answer-actions">
      <button type="button" class="dp-link" data-act="share">Copy link</button>
      ${
        canRate
          ? `<details class="dp-feedback"><summary>Rate this answer</summary>
        <form class="dp-feedback-form" data-request="${esc(response.request_id)}">
          <fieldset><legend>Was this answer right?</legend>
            <label><input type="radio" name="rating" value="up" required> Yes</label>
            <label><input type="radio" name="rating" value="down"> No</label></fieldset>
          <label>Reason <select name="reason"><option value="">None</option><option value="wrong_numbers">Wrong numbers</option>
            <option value="wrong_tool">Wrong tool</option><option value="should_answer">Should have answered</option>
            <option value="should_refuse">Should have refused</option><option value="unclear">Unclear</option>
            <option value="slow">Slow</option><option value="other">Other</option></select></label>
          <label class="dp-consent"><input type="checkbox" name="include_question"> Include my question</label>
          <p class="dp-caption dp-feedback-notice">Ratings are counted anonymously. Your question is stored only if you
            tick the box. No IP address is stored.</p>
          <button type="submit" class="button">Send rating</button><span class="dp-caption" role="status"></span>
        </form></details>`
          : ''
      }
      <details class="dp-code"><summary>Use this from your code</summary>
        <p class="dp-caption">The same request against the public API. A sleeping service needs a moment to start.</p>
        ${snippetMarkup(url, request)}
        <p><a href="#demos?demo=connect">Connect an AI client over MCP →</a></p></details>
    </div>
    <p class="dp-meta">${replay ? 'Recorded run' : 'Current run'} · ${esc(response.model_version || 'Version unavailable')}
    ${timing ? ' · ' + timing : ''} · ${price} per request</p>
    <p class="dp-caption">${esc(response.cost_scope || 'Metered inference cost only. Hosting and hardware excluded.')}</p>
  </article>`;
}
