/** Service status: this process (ops summary) and probe history (status branch). Shows only measured values. */

const escape = value => String(value ?? '').replace(/[&<>"']/g, ch =>
  ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
const fmt = (value, digits = 1) => Number.isFinite(value) ? value.toLocaleString('en-US', {maximumFractionDigits: digits}) : '—';
const pct = value => Number.isFinite(value) ? fmt(100 * value, 2) + '%' : '—';

async function getJSON(url, signal) {
  const response = await fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', signal});
  if (!response.ok || !(response.headers.get('content-type') || '').match(/json|text\/plain/)) throw new Error(String(response.status));
  return response.json();
}

function duration(seconds) {
  if (!Number.isFinite(seconds)) return '—';
  const h = Math.floor(seconds / 3600), m = Math.floor(seconds % 3600 / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}

/** The ops summary of the process that answered. Counters reset on restart. */
export function opsMarkup(summary) {
  const outcomes = Object.entries(summary.outcomes || {});
  const total = outcomes.reduce((sum, [, n]) => sum + n, 0);
  const latency = summary.latency || {};
  const planner = summary.planner || {};
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">This process</h2><span class="dp-label">Live</span></div>
    <dl class="dp-highlights">
      <div><dt>Version</dt><dd>${escape(summary.version)}</dd></div>
      <div><dt>Up for</dt><dd>${duration(summary.uptime_seconds)}</dd></div>
      <div><dt>Analyst requests</dt><dd>${fmt(total, 0)}</dd></div>
      <div><dt>p95 ask latency</dt><dd>${Number.isFinite(latency.p95_seconds_at_most) ? '≤ ' + fmt(latency.p95_seconds_at_most * 1000, 0) + ' ms' : '—'}</dd></div>
    </dl>
    <table class="dp-result-table"><tbody>
      <tr><th scope="row">Release</th><td><code>${escape((summary.release_id || 'unpinned').slice(0, 16))}</code></td></tr>
      <tr><th scope="row">Planner</th><td>${escape(planner.rules)} · LLM ${escape(planner.llm_mode || 'off')}${planner.llm ? ` · breaker ${escape(planner.llm.breaker)} · budget ${fmt(planner.llm.budget_remaining, 0)} of ${fmt(planner.llm.daily_cap, 0)} left today` : ''}</td></tr>
      <tr><th scope="row">Outcomes</th><td>${outcomes.map(([k, n]) => `${escape(k)} ${fmt(n, 0)}`).join(' · ') || 'None yet'}</td></tr>
      <tr><th scope="row">Admission queue</th><td>${fmt(summary.queue?.depth, 0)} waiting · up to ${fmt(summary.queue?.size, 0)} for ${fmt(summary.queue?.wait_seconds, 1)} s</td></tr>
      <tr><th scope="row">Distinct visitors (1 h)</th><td>${fmt(summary.rate_limit_keys_last_hour, 0)}</td></tr>
      <tr><th scope="row">Latency sample</th><td>${fmt(latency.count, 0)} requests · p50 ≤ ${fmt((latency.p50_seconds_at_most ?? NaN) * 1000, 0)} ms (histogram bucket bounds)</td></tr>
    </tbody></table>
    <p class="dp-caption">${escape(summary.scope || '')}</p></section>`;
}

/** Site and API versions from the newest probe that compared them. A difference is a notice, not downtime. */
function versionsMarkup(history) {
  if (!('versions_match' in history)) return '';
  const pair = `Site v${escape(history.site_version || '—')} · API v${escape(history.api_version || '—')}`;
  if (history.versions_match === null) return `<p class="dp-caption dp-versions">${pair} · could not compare</p>`;
  return history.versions_match
    ? `<p class="dp-caption dp-versions">${pair} · one version</p>`
    : `<p class="dp-caption dp-versions dp-warning" role="alert">${pair} · the site and the API differ, so the page may describe a release the API does not serve.</p>`;
}

/** Probe history written by the uptime workflow to the status branch. */
export function historyMarkup(history) {
  const windows = Object.entries(history.windows || {});
  const recent = Array.isArray(history.recent) ? history.recent.slice(-96) : [];
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">Probe history</h2><span class="dp-label">Recorded</span></div>
    <dl class="dp-highlights">${windows.map(([name, w]) => `<div><dt>Availability · ${escape(name)}</dt>
      <dd>${pct(w.availability)}</dd><div class="dp-caption">${fmt(w.ok, 0)} of ${fmt(w.probes, 0)} probes · p95 ask ${fmt(w.p95_ask_ms, 0)} ms${Number.isFinite(w.longest_gap_minutes) ? ' · longest gap ' + duration(w.longest_gap_minutes * 60) : ''}</div></div>`).join('')}</dl>
    ${recent.length ? `<div class="dp-probes" role="img" aria-label="Last ${recent.length} probes">${recent.map(p =>
      `<i class="${p.ok ? 'ok' : 'fail'}" title="${escape(p.at)} · ${p.ok ? 'ok' : 'failed'}${Number.isFinite(p.ask_ms) ? ' · ' + fmt(p.ask_ms, 0) + ' ms' : ''}"></i>`).join('')}</div>` : ''}
    ${versionsMarkup(history)}
    <p class="dp-caption">Counts only probes that ran. GitHub schedules are not exact, so gaps are shown as gaps, not as downtime. Updated ${escape(history.generated_at || '—')}.</p></section>`;
}

export function mountStatus(root, indicator, base, config, signal) {
  root.innerHTML = `<header class="dp-heading"><div><div class="eyebrow">Operations</div><h1>Is the analyst up?</h1>
    <p>Live counters from the process that answers, and the recorded probe history. Targets are in <a href="${escape((config.github_url || '') + '/blob/main/docs/SLO.md')}" target="_blank" rel="noopener noreferrer">SLO.md</a>.</p></div></header>
    <div class="dp-status-grid"><div class="dp-ops">${base ? 'Loading live counters…' : '<section class="dp-card"><p>No live API is configured for this page.</p></section>'}</div>
    <div class="dp-history">Loading probe history…</div></div>`;
  indicator.className = 'connection';
  indicator.innerHTML = '<span class="status-dot"></span>Status';
  if (base) {
    getJSON(base + '/v1/ops/summary', signal)
      .then(summary => { if (!signal.aborted) root.querySelector('.dp-ops').innerHTML = opsMarkup(summary); })
      .catch(() => { if (!signal.aborted) root.querySelector('.dp-ops').innerHTML = '<section class="dp-card"><p>The live API did not answer. It may be asleep; the probe history below still applies.</p></section>'; });
  }
  const url = config.status_summary_url;
  if (!url || !/^https:\/\/raw\.githubusercontent\.com\//.test(url)) {
    root.querySelector('.dp-history').innerHTML = '<section class="dp-card"><p>No probe history is configured.</p></section>';
    return;
  }
  getJSON(url, signal)
    .then(history => { if (!signal.aborted) root.querySelector('.dp-history').innerHTML = historyMarkup(history); })
    .catch(() => { if (!signal.aborted) root.querySelector('.dp-history').innerHTML = '<section class="dp-card"><p>No probe history has been recorded yet.</p></section>'; });
}
