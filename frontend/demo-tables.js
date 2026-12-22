/** Write SQL over the published tables, and see what the guard decides about it. */
import {chartMarkup, tableMarkup} from './analyst-answer.js?v=0.10.0-5ea342dd';
import {copyLink, number} from './analyst-ui.js?v=0.10.0-5ea342dd';
import {readJSON} from './api-client.js?v=0.10.0-5ea342dd';
import {proofLinks, reachApi, setSource} from './demo-parts.js?v=0.10.0-5ea342dd';
import {shareLink} from './live.js?v=0.10.0-5ea342dd';
import {HOSTILE, QUERIES} from './sql-examples.js?v=0.10.0-5ea342dd';
import {$, esc, nearest} from './ui.js?v=0.10.0-5ea342dd';

const decisions = {
  guard: 'Refused by the guard, before the database',
  database: 'Accepted by the guard, stopped by the database',
};

/** The decision, what the guard changed, and the rows. */
export function resultMarkup(result) {
  const ok = result.status === 'ok';
  const count = ok ? result.rows.length : 0;
  return `<section class="dp-guard" data-status="${ok ? 'ok' : 'rejected'}"><h2>What the guard saw</h2><dl>
      <div><dt>Decision</dt><dd><strong>${ok ? 'Accepted' : esc(decisions[result.stage] || 'Refused')}</strong></dd></div>
      ${
        ok
          ? `<div><dt>Tables</dt><dd>${result.tables.map(esc).join(', ')}</dd></div>
      <div><dt>Sent to DuckDB</dt><dd><code>${esc(result.sql)}</code></dd></div>`
          : `<div><dt>Reason</dt><dd>${esc(result.reason)}</dd></div>`
      }
      <div><dt>Server time</dt><dd>${number(result.ms, 1)} ms</dd></div></dl></section>
    ${
      ok
        ? `<h2>Result · ${count} ${count === 1 ? 'row' : 'rows'}</h2>${chartMarkup(result, result.chart)}
      <div class="dp-scroll" tabindex="0" role="group" aria-label="Query result">${tableMarkup(result)}</div>`
        : ''
    }`;
}

const schemaMarkup = tables =>
  `<details class="dp-detail dp-tables"><summary>Six tables you can read</summary><ul>${tables
    .map(
      table => `<li><strong>${esc(table.name)}</strong> · ${number(table.rows)} ${table.rows === 1 ? 'row' : 'rows'}<br>
      ${esc(table.description)}
      <br><code>${table.columns.map(column => esc(column.name)).join(', ')}</code></li>`,
    )
    .join('')}</ul></details>`;

const chips = (list, kind) =>
  list.map(([label], index) => `<button type="button" data-${kind}="${index}">${esc(label)}</button>`).join('');

/** @param {HTMLElement} root @param {import('./types.d.ts').DemoContext} context */
export function mount(root, context) {
  const {base, signal, share, record} = context;
  root.innerHTML = `<p class="dp-lead">Write one SELECT over the study's tables. A guard checks it before it reaches the database.</p>
    <div class="dp-suggestions" role="group" aria-label="Example queries">${chips(QUERIES, 'query')}</div>
    <form class="dp-demo-form">
      <label for="dp-sql">Query</label>
      <textarea id="dp-sql" rows="9" maxlength="1500" spellcheck="false" autocapitalize="off" required></textarea>
      <button class="button primary" type="submit" data-run ${base ? '' : 'disabled'}>Run live</button>
      <button class="dp-link" type="button" data-copy>Copy link to this query</button>
      <p class="dp-caption">Limits: 1,500 characters, 3 table references, 200 rows, 1 second, 10 queries a minute. DuckDB dialect.</p>
    </form>
    ${record ? schemaMarkup(record.tables) : ''}
    <details class="dp-detail dp-hostile"><summary>Try a query that must not work</summary>
      <div class="dp-attacks">${chips(HOSTILE, 'hostile')}</div></details>
    <div class="dp-row dp-demo-state"><p role="status"></p><span></span></div>
    <div id="dp-sql-result"></div>
    ${proofLinks('src/datapilot/agent/sql_guard.py', 'tests/test_sandbox.py', 'docs/adr/0005-visitor-sql-over-published-tables.md')}`;
  const form = $('form', root);
  const field = $('#dp-sql', root);
  const run = $('[data-run]', root);
  const status = $('.dp-demo-state [role=status]', root);
  const source = $('.dp-demo-state span', root);
  const output = $('#dp-sql-result', root);

  function showRecord() {
    const saved = record?.results.find(item => item.query === field.value.trim());
    output.innerHTML = saved
      ? resultMarkup(saved.result)
      : '<p>There is no recorded result for this query. Run it live.</p>';
    source.className = '';
    source.textContent = '';
    if (saved) setSource(source, record.recorded_at);
  }
  function choose(sql) {
    field.value = sql;
    status.textContent = '';
    showRecord();
  }
  root.addEventListener('click', event => {
    const button = nearest(event, '[data-query],[data-hostile]');
    if (!button || run.dataset.busy) return;
    const {query, hostile} = button.dataset;
    choose((query ? QUERIES[query] : HOSTILE[hostile])[1]);
  });
  field.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (run.disabled) return;
    const sql = field.value.trim();
    run.disabled = true;
    run.dataset.busy = 'true';
    try {
      if (await reachApi(context, status)) {
        const result = await readJSON(base + '/v1/analyst/sql', {signal, timeout: 15000, body: {sql}});
        if (!['ok', 'rejected'].includes(result.status)) throw new Error('The API returned an incomplete result.');
        output.innerHTML = resultMarkup(result);
        setSource(source, '');
        status.textContent =
          result.status === 'ok' ? `Accepted. Rows: ${result.rows.length}.` : `Not run to the end: ${result.reason}`;
      }
    } catch (error) {
      if (signal.aborted) return;
      showRecord();
      status.textContent = error.message;
    }
    run.disabled = false;
    delete run.dataset.busy;
  });
  $('[data-copy]', root).addEventListener('click', event =>
    copyLink(event.target, shareLink(window.location, {demo: 'tables', sql: field.value.trim()})),
  );
  choose(share.sql || QUERIES[0][1]);
}
