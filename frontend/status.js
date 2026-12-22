/** Service status: this process (ops summary) and probe history (status branch). Shows only measured values. */
import {proofCards} from './status-proof.js?v=0.10.0-5ea342dd';
import {$, esc} from './ui.js?v=0.10.0-5ea342dd';

const fmt = (value, digits = 1) =>
  Number.isFinite(value) ? value.toLocaleString('en-US', {maximumFractionDigits: digits}) : '—';
const pct = value => (Number.isFinite(value) ? fmt(100 * value, 2) + '%' : '—');

async function getText(url, signal) {
  const response = await fetch(url, {
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    cache: 'no-store',
    signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
  });
  if (!response.ok || !(response.headers.get('content-type') || '').match(/json|text\/plain/))
    throw new Error(String(response.status));
  return response.text();
}

const getJSON = async (url, signal) => JSON.parse(await getText(url, signal));

function duration(seconds) {
  if (!Number.isFinite(seconds)) return '—';
  const h = Math.floor(seconds / 3600),
    m = Math.floor((seconds % 3600) / 60);
  return h ? `${h} h ${m} min` : `${m} min`;
}

/** The ops summary of the process that answered. Counters reset on restart. */
export function opsMarkup(summary) {
  const outcomes = Object.entries(summary.outcomes || {});
  const total = outcomes.reduce((sum, [, n]) => sum + n, 0);
  const latency = summary.latency || {};
  const planner = summary.planner || {};
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">This process</h2><span class="dp-label">Live</span></div>
    <div class="dp-health"><strong>API responded</strong><span>Process counters reset on restart</span></div>
    <dl class="dp-highlights">
      <div><dt>Version</dt><dd>${esc(summary.version)}</dd></div>
      <div><dt>Up for</dt><dd>${duration(summary.uptime_seconds)}</dd></div>
      <div><dt>Analyst requests</dt><dd>${fmt(total, 0)}</dd></div>
      <div><dt>p95 ask latency</dt><dd>${
        Number.isFinite(latency.p95_seconds_at_most) ? '≤ ' + fmt(latency.p95_seconds_at_most * 1000, 0) + ' ms' : '—'
      }</dd></div>
    </dl>
    <table class="dp-result-table"><tbody>
      <tr><th scope="row">Release</th><td><code>${esc(summary.release_id || 'unpinned')}</code></td></tr>
      <tr><th scope="row">Planner</th><td>${esc(planner.rules)} · LLM ${esc(planner.llm_mode || 'off')}${
        planner.llm
          ? ` · breaker ${esc(planner.llm.breaker)} · budget ${fmt(
              planner.llm.budget_remaining,
              0,
            )} of ${fmt(planner.llm.daily_cap, 0)} left today`
          : ''
      }</td></tr>
      <tr><th scope="row">Outcomes</th><td>${outcomes.map(([k, n]) => `${esc(k)} ${fmt(n, 0)}`).join(' · ') || 'None yet'}</td></tr>
      <tr><th scope="row">Admission queue</th><td>${fmt(summary.queue?.depth, 0)} waiting · up to
        ${fmt(summary.queue?.size, 0)} for ${fmt(summary.queue?.wait_seconds, 1)} s</td></tr>
      <tr><th scope="row">Rate-limit keys (1 h)</th><td>${fmt(summary.rate_limit_keys_last_hour, 0)}</td></tr>
      <tr><th scope="row">Latency sample</th><td>${fmt(latency.count, 0)} requests · p50 ≤ ${fmt(
        (latency.p50_seconds_at_most ?? NaN) * 1000,
        0,
      )} ms (histogram bucket bounds)</td></tr>
    </tbody></table>
    <p class="dp-caption">${esc(summary.scope || '')}</p></section>`;
}

/** Site and API versions from the newest probe that compared them. A difference is a notice, not downtime. */
function versionsMarkup(history) {
  if (!('versions_match' in history)) return '';
  const pair = `Site v${esc(history.site_version || '—')} · API v${esc(history.api_version || '—')}`;
  if (history.versions_match === null) return `<p class="dp-caption dp-versions">${pair} · could not compare</p>`;
  return history.versions_match
    ? `<p class="dp-caption dp-versions">${pair} · one version</p>`
    : `<p class="dp-caption dp-versions dp-warning" role="alert">${pair} · the site and the API differ, so the page may
      describe a release the API does not serve.</p>`;
}

/** Whether the site answered the newest probe that checked it. A site that does not answer is a notice, not API downtime. */
function siteMarkup(history) {
  if (!('site_ok' in history)) return '';
  if (history.site_ok) return '<p class="dp-caption dp-site">The site answered the last probe.</p>';
  const n = Number.isFinite(history.site_failures) ? history.site_failures : 1;
  return `<p class="dp-caption dp-site dp-warning" role="alert">The site did not answer the last ${
    n === 1 ? 'probe' : fmt(n, 0) + ' probes'
  }. The API figures above are measured separately and are not affected.</p>`;
}

/** Counts first; a share only when the window holds enough probes (docs/DECISIONS.md, 2026-12-17). */
function windowMarkup(name, w) {
  const counts = `${fmt(w.ok, 0)} of ${fmt(w.probes, 0)} probes answered`;
  const share = Number.isFinite(w.availability)
    ? `availability ${pct(w.availability)}`
    : w.probes
      ? 'not enough probes yet for a share'
      : 'no probes yet';
  const parts = [
    Number.isFinite(w.scheduled) ? `${fmt(w.scheduled, 0)} were scheduled` : '',
    share,
    w.ok ? `p95 ask ${fmt(w.p95_ask_ms, 0)} ms` : '',
    Number.isFinite(w.longest_gap_minutes) ? 'longest gap ' + duration(w.longest_gap_minutes * 60) : '',
  ].filter(Boolean);
  return `<div><dt>Probes · ${esc(name)}</dt><dd>${counts}</dd><div class="dp-caption">${parts.join(' · ')}</div></div>`;
}

function recentHistory(recent, history) {
  if (!recent.length) return '<p class="dp-caption">No recent checks in this record.</p>';
  const last = recent.at(-1);
  const failures = recent.filter(row => row.ok === false);
  return `<div class="dp-health" data-failed="${!last.ok}">
      <strong>Last probe ${last.ok ? 'passed' : 'failed'}</strong>
      <span>${esc(last.at)}${Number.isFinite(last.ask_ms) ? ' · ' + fmt(last.ask_ms, 0) + ' ms' : ''}</span>
    </div>
    <div class="dp-probes" role="img" aria-label="${failures.length} failures among the last ${recent.length} probes, oldest first">${recent
      .map(
        p =>
          `<i class="${p.ok ? 'ok' : 'fail'}" title="${esc(p.at)} · ${p.ok ? 'ok' : 'failed'}${
            Number.isFinite(p.ask_ms) ? ' · ' + fmt(p.ask_ms, 0) + ' ms' : ''
          }"></i>`,
      )
      .join('')}</div>
    <details class="dp-detail"><summary>Recent incidents · ${failures.length} failed checks in ${recent.length} probes</summary>
      <p>Each check tests readiness and the answer to one question. A failed check cannot establish a full outage or its duration.</p>
      ${history.question ? `<p>Probe question · ${esc(history.question)}</p>` : ''}
      ${
        failures.length
          ? `<ol class="dp-incidents">${[...failures]
              .reverse()
              .map(
                f =>
                  `<li><time>${esc(f.at)}</time> · failed${Number.isFinite(f.ask_ms) ? ' · ' + fmt(f.ask_ms, 0) + ' ms' : ''}</li>`,
              )
              .join('')}</ol>`
          : ''
      }
    </details>
    ${
      history.last_release_id
        ? `<p class="dp-caption">Latest observed API release · <code>${esc(history.last_release_id)}</code></p>`
        : ''
    }`;
}

/** Probe history written by the uptime workflow to the status branch. */
export function historyMarkup(history) {
  const windows = Object.entries(history.windows || {});
  const recent = Array.isArray(history.recent) ? history.recent.slice(-96) : [];
  return `<section class="dp-card"><div class="dp-row"><h2 class="dp-title">Probe history</h2><span class="dp-label">Recorded</span></div>
    <dl class="dp-highlights">${windows.map(([name, w]) => windowMarkup(name, w)).join('')}</dl>
    ${recentHistory(recent, history)}

    ${siteMarkup(history)}
    ${versionsMarkup(history)}
    <p class="dp-caption">Counts only probes that ran. A share is shown only from ${fmt(
      history.share_rule?.min_probes ?? 20,
      0,
    )} probes and half of the scheduled ones. Gaps in the GitHub schedule count as missing data. Updated
      ${esc(history.generated_at || '—')}.</p></section>`;
}

/** The committed wake benchmark (docs/benchmarks/analyst-wake.json): seconds until a restarted process answered. */
export function wakeMarkup(report) {
  const trials = Array.isArray(report?.trials) ? report.trials : [];
  if (!trials.length) return '';
  const seconds = value => (Number.isFinite(value) ? fmt(value, 1) + ' s' : '—');
  return `<section class="dp-card dp-wake"><div class="dp-row"><h2 class="dp-title">Wake time</h2><span
    class="dp-label">Recorded</span></div>
    <dl class="dp-highlights">
      <div><dt>Median to ready</dt><dd>${seconds(report.median_seconds)}</dd></div>
      <div><dt>Slowest trial</dt><dd>${seconds(report.max_seconds)}</dd></div>
      <div><dt>Trials</dt><dd>${fmt(trials.length, 0)}${
        Number.isFinite(report.timeouts) && report.timeouts ? ` · ${fmt(report.timeouts, 0)} timed out` : ''
      }</dd></div>
    </dl>
    <p class="dp-caption">Seconds from a restart until a new process answered <code>/ready</code>, measured ${esc(
      String(report.measured_at || '—').slice(0, 10),
    )}. ${esc(report.note || '')}</p></section>`;
}

/**
 * @param {HTMLElement} root
 * @param {import('./types.d.ts').PageContext} context
 */
export function mount(root, {indicator, base, config, signal}) {
  root.innerHTML = `<header class="dp-heading"><div><div class="eyebrow">Operations</div><h1>Is the analyst up?</h1>
    <p>Live counters, independent probes, the nightly evaluation and every published number with its report. The 30-day
      availability target is 99%.</p>
    <div class="dp-heading-actions"><a class="dp-heading-link"
      href="https://github.com/JASHD12/datapilot/blob/main/docs/SLO.md" target="_blank" rel="noopener noreferrer">Service targets ↗</a>
      <a class="dp-heading-link" href="https://github.com/JASHD12/datapilot/blob/main/docs/RUNBOOK.md" target="_blank"
        rel="noopener noreferrer">Operations runbook ↗</a>
      <a class="dp-heading-link" href="#analyst">Try the analyst →</a></div></div></header>
    <div class="dp-status-grid"><div class="dp-ops">${
      base
        ? '<section class="dp-card"><h2>This process</h2><p>Loading live counters…</p></section>'
        : '<section class="dp-card"><p>No live API is configured for this page.</p></section>'
    }</div>
    <div class="dp-history"><p class="dp-caption">Loading the recorded checks…</p></div><div class="dp-eval-slot"></div>
    <div class="dp-deploy-slot"></div><div class="dp-wake-slot"></div><div class="dp-ledger-slot"></div></div>`;
  function setIndicator(message, online = false) {
    indicator.className = online ? 'connection' : 'connection replay';
    indicator.innerHTML = '<span class="status-dot"></span>' + esc(message);
  }
  setIndicator(base ? 'Checking API' : 'Recorded status');
  const url = config.status_summary_url;
  const known = Boolean(url) && /^https:\/\/raw\.githubusercontent\.com\//.test(url);
  const cards = proofCards({statusUrl: known ? url : null, getText: name => getText(name, signal)});
  cards.push({
    slot: '.dp-wake-slot',
    html: getJSON('analyst-wake.json', signal).then(wakeMarkup, () => ''),
  });
  cards.push({
    slot: '.dp-history',
    html: known
      ? getJSON(url, signal).then(
          history =>
            historyMarkup(history) +
            `<a class="dp-heading-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open probe history JSON ↗</a>`,
          () => '<section class="dp-card"><p>Probe history could not be loaded. Availability is unknown.</p></section>',
        )
      : Promise.resolve('<section class="dp-card"><p>No probe history is configured.</p></section>'),
  });
  if (base)
    cards.push({
      slot: '.dp-ops',
      html: getJSON(base + '/v1/ops/summary', signal).then(
        summary => {
          if (!signal.aborted) setIndicator('API responded', true);
          return opsMarkup(summary);
        },
        () => {
          if (!signal.aborted) setIndicator('API unavailable');
          return (
            '<section class="dp-card"><h2>This process</h2><p>Live counters are unavailable. The API may be asleep. The ' +
            'recorded checks load independently.</p></section>'
          );
        },
      ),
    });
  // Draw the cards together, so that none pushes another down. A slow source holds the others up for 2.5 s at most.
  const together = Promise.race([
    Promise.all(cards.map(card => card.html)),
    new Promise(resolve => setTimeout(resolve, 2500)),
  ]);
  cards.forEach(async ({slot, html, wire}) => {
    await together;
    const markup = await html;
    if (signal.aborted) return;
    const element = $(slot, root);
    element.innerHTML = markup;
    wire?.(element);
  });
}
