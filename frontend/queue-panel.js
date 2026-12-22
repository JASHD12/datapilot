/** The review capacity simulator. */
import {glyph, number, percent, saved} from './analyst-ui.js?v=0.10.0-5ea342dd';
import {curvesMarkup, setupCurves} from './queue-chart.js?v=0.10.0-5ea342dd';
import {esc} from './ui.js?v=0.10.0-5ea342dd';

const policies = {
  promise: 'Shortest promise',
  model: 'Logistic model',
  freight: 'Highest freight',
  random: 'Random, expected',
};

export function comparisonMarkup(queue, k) {
  const values = queue.at(k);
  return Object.entries(policies)
    .map(([key, label]) => {
      const stat = values[key];
      // Fractional blocks are expectations under uniform selection without replacement.
      const blocks = Array.from(
        {length: queue.late},
        (_, i) => `<i style="--filled:${Math.max(0, Math.min(1, stat.hits - i)) * 100}%"></i>`,
      ).join('');
      return `<div class="dp-policy" data-policy="${key}">
      <div class="dp-row"><span>${label}</span><strong>${number(stat.hits)} / ${queue.late}</strong></div>
      <div class="dp-blocks" aria-hidden="true">${blocks}</div>
    </div>`;
    })
    .join('');
}

// The real markup with empty values, hidden until the sample loads. The page keeps its height at every width.
export const emptyQueue = {
  capacity: 400,
  late: 11,
  train: 0,
  holdout: 0,
  cutoff: '',
  pair: () => ({onlyA: 0, onlyB: 0, both: 0, p: 1}),
  at: () =>
    Object.fromEntries(
      Object.keys(policies).map(key => [key, {hits: 0, missed: 0, onTime: 0, recall: 0, precision: 0}]),
    ),
};

export function drawQueue(root, queue) {
  const k = Math.min(saved.capacity, queue.capacity);
  const preset = [20, 40, 80].filter(n => n <= queue.capacity);
  const pair = [40, 80].filter(n => n <= queue.capacity).map(n => queue.at(n));
  const compare =
    pair.length === 2
      ? `<details class="dp-detail dp-method dp-pair">
    <summary>Compare 40 vs 80 orders</summary>
    <table><thead><tr><th>Late orders found</th><th>At 40</th><th>At 80</th><th>Change</th></tr></thead>
      <tbody>${Object.entries(policies)
        .map(([key, name]) => {
          const [start, end] = pair.map(row => row[key].hits);
          return `<tr><th scope="row">${name}</th><td>${number(start)}</td><td>${number(end)}</td><td>${
            end > start ? '+' : ''
          }${number(end - start)}</td></tr>`;
        })
        .join('')}</tbody></table>
      <p>Doubling the review budget adds ${number(
        pair[1].promise.hits - pair[0].promise.hits,
      )} late order to the shortest-promise queue. The random row shows an average.</p>
    </details>`
      : '';
  root.innerHTML = `<div class="dp-queue">
    <div class="dp-budget">
      <div class="dp-row"><h2 class="dp-title">${glyph('queue')}Review capacity</h2><span class="dp-label dp-sim">Simulator</span></div>
      <p class="dp-queue-scope">How many orders can you check?</p>
      <div class="dp-control">
        <div class="dp-row dp-amount"><output for="dp-capacity" id="dp-count"></output>
        <div class="dp-presets">${preset
          .map(n => `<button type="button" aria-label="Review ${n} orders" data-count="${n}">${n}</button>`)
          .join('')}</div></div>
        <input id="dp-capacity" type="range" min="0" max="${queue.capacity}" value="${k}" step="1" aria-label="Orders to review">
        <div class="dp-row dp-range"><span>0 orders</span><span>${queue.capacity} orders</span></div>
      </div>
      <p id="dp-insight" aria-live="polite" aria-atomic="true"></p>
    </div>
    <div class="dp-policies">
      <h3 class="dp-queue-label">Late deliveries found <span>${queue.late} in this sample</span></h3>
      <div id="dp-comparison">${comparisonMarkup(queue, k)}</div>
      <p class="dp-queue-note">Each block represents one late order. Random shows the expected count.</p>
    </div>
    </div>
    ${curvesMarkup(queue, saved.lists)}
    <p class="dp-boundary">Only ${queue.late} of ${queue.capacity} sampled orders arrived late. These rankings cannot
      tell us whether reviewing orders would prevent delays.</p>
    <div class="dp-inspect">${compare}
    <details class="dp-detail dp-method"><summary>Precision, recall and ranking method</summary>
      <div id="dp-breakdown"></div>
      <p>The logistic model trained on ${number(queue.train)} earlier orders. This simulation uses ${queue.capacity}
        evenly spaced rows from its ${number(queue.holdout)}-order holdout, starting ${esc(queue.cutoff.slice(0, 10))}.</p>
      <p>Each policy sorts by shortest promised duration, highest model score or highest freight value. Original sample
        order breaks ties. Scores are uncalibrated. Precision is the share of the queue that arrived late. Recall is the share
  of late orders found.</p>
      <a href="#models">Inspect the models →</a>
    </details></div>`;
  const slider = root.querySelector('#dp-capacity');
  const updateCurves = setupCurves(root.querySelector('.dp-curves'), queue, slider, saved.lists);
  function change() {
    const count = (saved.capacity = slider.valueAsNumber);
    const label = `${count} of ${queue.capacity} orders (${percent(count / queue.capacity)})`;
    slider.setAttribute('aria-valuetext', label);
    slider.style.setProperty('--reviewed', (100 * count) / queue.capacity + '%');
    root.querySelector('#dp-count').innerHTML =
      `<b>${count}</b> / ${queue.capacity} <small>${percent(count / queue.capacity)}</small>`;
    root
      .querySelectorAll('[data-count]')
      .forEach(button => button.setAttribute('aria-pressed', Number(button.dataset.count) === count));
    const values = queue.at(count);
    // Keep the blocks in place so only changes in coverage animate.
    for (const row of root.querySelectorAll('[data-policy]')) {
      const hits = values[row.dataset.policy].hits;
      row.querySelector('strong').textContent = `${number(hits)} / ${queue.late}`;
      row
        .querySelectorAll('i')
        .forEach((el, i) => el.style.setProperty('--filled', `${Math.max(0, Math.min(1, hits - i)) * 100}%`));
    }
    root.querySelector('#dp-insight').innerHTML =
      `At <strong>${count}</strong> reviews, shortest promise finds <strong>${values.promise.hits} of
        ${queue.late}</strong> late orders. The logistic model finds <strong>${values.model.hits}</strong>.`;
    root.querySelector('#dp-breakdown').innerHTML =
      `<table><thead><tr><th>Queue</th><th>Late missed</th><th>On time</th><th>Precision</th><th>Recall</th></tr></thead>
      <tbody>${Object.entries(policies)
        .map(
          ([key, name]) =>
            `<tr><th scope="row">${name}</th><td>${number(values[key].missed)}</td><td>${number(values[key].onTime)}</td><td>${percent(
              values[key].precision,
            )}</td><td>${percent(values[key].recall)}</td></tr>`,
        )
        .join('')}</tbody></table>`;
    updateCurves(count);
  }
  slider.addEventListener('input', change);
  root.querySelectorAll('[data-count]').forEach(button =>
    button.addEventListener('click', () => {
      slider.value = button.dataset.count;
      slider.dispatchEvent(new Event('input'));
    }),
  );
  change();
}
