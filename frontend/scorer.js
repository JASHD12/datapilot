/** Score one order, or a 50-row sample of the public holdout, with the exported late-delivery model. */
import {esc} from './ui.js?v=0.10.0-5c61732c';
import {linearPredict} from './review-queue.js?v=0.10.0-5c61732c';

const fmt = (value, digits = 3) => Number(value).toLocaleString('en-US', {maximumFractionDigits: digits});
const FIELDS = [
  ['order_value', 'Order value (BRL)', 0, 1000000, 0.01, 120],
  ['freight_value', 'Freight (BRL)', 0, 100000, 0.01, 18],
  ['promised_days', 'Promised days', 0, 365, 1, 21],
  ['items_count', 'Items', 1, 1000, 1, 1],
];
const sigmoid = z => 1 / (1 + Math.exp(-z));

/** The order's position among the 400 public sample rows, by the same model score (1 = reviewed first). */
export function queueRank(model, task, values) {
  const score = linearPredict(model, values);
  const higher = task.test.x.filter(
    row => linearPredict(model, Object.fromEntries(task.features.map((key, i) => [key, row[i]]))) > score,
  ).length;
  return {rank: higher + 1, of: task.test.x.length, score: sigmoid(score)};
}

/** The first `n` holdout rows as CSV with the API's column names. Inputs only, no outcomes. */
export function sampleCSV(task, n = 50) {
  const columns = FIELDS.map(([key]) => key).filter(key => task.features.includes(key));
  const rows = task.test.x.slice(0, n).map(row => columns.map(key => row[task.features.indexOf(key)]).join(','));
  return [columns.join(','), ...rows].join('\n') + '\n';
}

/** @param {string} url @param {{signal: AbortSignal, json?: unknown, form?: FormData}} request */
async function post(url, {signal, json, form}) {
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    signal,
    ...(json ? {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(json)} : {body: form}),
  });
  if (response.status === 401) throw new Error('Batch scoring needs an API key on this deployment.');
  if (response.status === 429) throw new Error('The request limit was reached. Please try again later.');
  if (!response.ok || !(response.headers.get('content-type') || '').includes('application/json')) {
    throw new Error('The scoring API is unavailable. It may be starting up.');
  }
  return response.json();
}

/** Draw the form at once. `data` resolves to the snapshot and the sample, which only a submitted form needs. */
export function mountScorer(root, {base, data, signal}) {
  const loaded = data
    .then(([snapshot, sample]) => {
      const model = snapshot.browser_models?.classification;
      const task = sample.tasks?.classification;
      if (!model || !task) throw new Error();
      return {model, task};
    })
    .catch(() => {
      throw new Error('The order scorer needs the order sample, which could not be loaded.');
    });
  loaded.catch(() => {
    /* Reported when a form is submitted. */
  });
  root.innerHTML = `<div class="dp-row"><h2 class="dp-title">Score an order</h2>
      <span class="dp-label">${base ? 'Live API' : 'In your browser'}</span></div>
    <p class="dp-caption">The same four-input logistic model as the review queue. The score is uncalibrated; the rank
      shows where this order would sit among the 400 sample orders.</p>
    <form class="dp-score-form">${FIELDS.map(
      ([key, label, min, max, step, value]) => `<label>${label}
      <input name="${key}" type="number" inputmode="decimal" min="${min}" max="${max}" step="${step}" value="${value}" required></label>`,
    ).join('')}
      <button type="submit" class="button primary">Score order</button></form>
    <div class="dp-score-result" aria-live="polite"></div>
    ${
      base
        ? `<details class="dp-detail"><summary>Score 50 sample orders as a CSV file</summary>
      <p class="dp-caption">Sends the first 50 public holdout rows (inputs only) to <code>/v1/predict/batch/csv</code>.</p>
      <button type="button" class="button" data-batch>Score the sample file</button><div class="dp-batch-result"
        aria-live="polite"></div></details>`
        : ''
    }`;
  const form = root.querySelector('form');
  const out = root.querySelector('.dp-score-result');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const values = Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, Number(v)]));
    let position;
    try {
      const {model, task} = await loaded;
      position = queueRank(model, task, values);
    } catch (error) {
      if (!signal.aborted) out.textContent = error.message;
      return;
    }
    const rank = `rank <strong>${position.rank}</strong> of ${position.of} in the sample queue`;
    let html = `<p><strong>${fmt(position.score)}</strong> score · ${rank}</p>`;
    if (base) {
      out.textContent = 'Scoring…';
      try {
        const api = await post(base + '/v1/predict/late-delivery', {signal, json: values});
        const version = `Model ${esc(api.model?.name || '')} · ${esc(api.model?.bundle_version || '')}.`;
        html = `<p><strong>${fmt(api.late_probability)}</strong> API score · ${esc(api.risk_band)} band · ${rank}</p>
          <ul class="dp-reasons">${(api.reasons || [])
            .map(r => `<li>${esc(r.feature)} ${esc(r.direction)} the score (${fmt(r.contribution)})</li>`)
            .join('')}</ul>
          ${(api.warnings || []).map(w => `<p class="dp-caption">⚠ ${esc(w)}</p>`).join('')}
          <p class="dp-caption">${esc(api.note || '')} ${version}</p>`;
      } catch (error) {
        html += `<p class="dp-caption">${esc(error.message)} Showing the browser computation.</p>`;
      }
    }
    if (!signal.aborted) out.innerHTML = html;
  });
  root.querySelector('[data-batch]')?.addEventListener('click', async event => {
    const target = root.querySelector('.dp-batch-result');
    const button = event.currentTarget;
    button.disabled = true;
    target.textContent = 'Scoring 50 orders…';
    try {
      const csv = sampleCSV((await loaded).task);
      const form = new FormData();
      form.append('file', new Blob([csv], {type: 'text/csv'}), 'sample-orders.csv');
      const result = await post(base + '/v1/predict/batch/csv', {signal, form});
      const lines = csv.trim().split('\n');
      const rows = result.predictions.map(
        (p, i) => `${lines[i + 1]},${p.late_probability},${p.risk_band},${p.predicted_days}`,
      );
      const download = [lines[0] + ',late_probability,risk_band,predicted_days', ...rows].join('\n') + '\n';
      const url = URL.createObjectURL(new Blob([download], {type: 'text/csv'}));
      target.innerHTML = `<p>${result.count} orders scored · model ${esc(result.model_version)}</p>
        <div class="dp-table-wrap"><table
 class="dp-result-table"><thead><tr><th>Row</th><th>Score</th><th>Band</th><th>Predicted days</th></tr></thead>
        <tbody>${result.predictions
          .slice(0, 10)
          .map(
            (p, i) =>
              `<tr><td>${i + 1}</td><td>${fmt(p.late_probability)}</td><td>${esc(p.risk_band)}</td><td>${fmt(
                p.predicted_days,
                1,
              )}</td></tr>`,
          )
          .join('')}</tbody></table></div>
        <a href="${url}" download="datapilot-scored-orders.csv">Download all ${result.count} rows as CSV</a>`;
    } catch (error) {
      target.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
}
