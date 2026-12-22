/** The curves of the review simulator: each list at every budget, next to what a random list finds. */
import {copyLink, number} from './analyst-ui.js?v=0.10.0-5c61732c';
import {shareLink} from './live.js?v=0.10.0-5c61732c';
import {chanceAtLeast, randomBand, randomChances} from './review-queue.js?v=0.10.0-5c61732c';
import {$, $$, esc} from './ui.js?v=0.10.0-5c61732c';

const names = {promise: 'Shortest promise', model: 'Logistic model', freight: 'Highest freight'};
const lists = Object.keys(names);
const budgets = [20, 40, 80, 120, 200];
const repo = 'https://github.com/JASHD12/datapilot/blob/main/';

/** Two digits are enough for a chance. Very small ones are named as such. */
export function chanceText(value) {
  if (value >= 0.9995) return '100%';
  if (value < 0.00001) return 'under 0.001%';
  return `${Number((100 * value).toPrecision(2))}%`;
}

const pText = p => (p < 0.001 ? 'p < 0.001' : `p = ${p.toFixed(3)}`);
const perLate = (k, hits) => (hits ? number(k / hits, 1) : '—');

/** Steps from 0 to the full sample. The drawing is 400 by 11 and stretches with the page. */
function paths(queue) {
  const top = value => queue.late - value;
  const curves = Object.fromEntries(lists.map(key => [key, `M0 ${queue.late}`]));
  let high = `M0 ${queue.late}`,
    low = '',
    before = 0;
  for (let k = 1; k <= queue.capacity; k++) {
    const values = queue.at(k);
    for (const key of lists) curves[key] += `H${k}V${top(values[key].hits)}`;
    const band = randomBand(randomChances(queue.capacity, queue.late, k));
    high += `H${k}V${top(band.high)}`;
    low = `V${top(band.low)}H${k - 1}V${top(before)}${low}`;
    before = band.low;
  }
  return {curves, band: `${high}${low}Z`};
}

function budgetTable(queue) {
  const rows = budgets
    .filter(k => k <= queue.capacity)
    .map(k => {
      const values = queue.at(k);
      const chances = randomChances(queue.capacity, queue.late, k);
      const band = randomBand(chances);
      return `<tr><th scope="row">${k}</th>${lists.map(key => `<td>${values[key].hits}</td>`).join('')}
        <td>${number(values.random.hits)}</td><td>${band.low}–${band.high}</td>
        <td>${chanceText(chanceAtLeast(chances, values.promise.hits))}</td></tr>`;
    })
    .join('');
  return `<table><thead><tr><th scope="col">Reviews</th>${lists.map(key => `<th scope="col">${names[key]}</th>`).join('')}
    <th scope="col">Random, mean</th><th scope="col">Random, 95%</th>
    <th scope="col">Random finds as many as shortest promise</th></tr></thead><tbody>${rows}</tbody></table>`;
}

const options = selected =>
  lists.map(key => `<option value="${key}"${key === selected ? ' selected' : ''}>${names[key]}</option>`).join('');

/** @param {any} queue @param {string[]} pick The two lists to compare. */
export function curvesMarkup(queue, [a, b]) {
  const {curves, band} = paths(queue);
  return `<section class="dp-curves" aria-labelledby="dp-curves-title">
    <h3 id="dp-curves-title">Late orders found at every budget</h3>
    <div class="dp-plot" role="img" aria-label="Three rankings against the 95% range of a random list. The table below holds the values.">
      <span class="dp-y" style="top:0">${queue.late}</span><span class="dp-y" style="top:100%">0</span>
      <svg viewBox="0 0 ${queue.capacity} ${queue.late}" preserveAspectRatio="none" aria-hidden="true">
        <path class="dp-band" d="${band}"/>
        ${lists.map(key => `<path data-list="${key}" d="${curves[key]}"/>`).join('')}
      </svg>
      <i class="dp-marker"></i><i class="dp-cross" hidden></i><div class="dp-tip" hidden></div>
    </div>
    <div class="dp-row dp-x"><span>0</span><span>Orders reviewed</span><span>${queue.capacity}</span></div>
    <ul class="dp-legend">${lists.map(key => `<li data-list="${key}">${names[key]}</li>`).join('')}
      <li data-list="random">Random list, 95% of draws</li></ul>
    <p class="dp-random"></p>
    <div class="dp-scroll" tabindex="0" role="group" aria-label="The three lists at this budget"><table class="dp-result-table dp-odds">
      <thead><tr><th scope="col">List</th><th scope="col">Late orders found</th><th scope="col">A random list finds as many</th>
        <th scope="col">Reviews per late order</th></tr></thead><tbody></tbody></table></div>
    <div class="dp-pick" role="group" aria-label="Compare two lists">
      <label>Compare <select data-pick="0">${options(a)}</select></label>
      <label>with <select data-pick="1">${options(b)}</select></label>
      <button type="button" class="dp-link" data-act="copy">Copy link to this view</button></div>
    <p class="dp-paired"></p>
    <p class="dp-caption">The promise list was first noticed on this same sample. Its low probability describes these
      ${queue.capacity} orders and does not confirm an effect. The range holds for one budget at a time.</p>
    <details class="dp-detail dp-method"><summary>Show the chart as a table</summary>
      <div class="dp-scroll" tabindex="0" role="group" aria-label="Late orders found by budget">${budgetTable(queue)}</div></details>
    <p class="dp-proof"><a href="${repo}frontend/review-queue.js" target="_blank" rel="noopener noreferrer">Code</a>
      <a href="${repo}scripts/test_analyst_browser.mjs" target="_blank" rel="noopener noreferrer">Test</a>
      <a href="${repo}docs/EXPERIMENT_DESIGN.md" target="_blank" rel="noopener noreferrer">Report</a></p>
  </section>`;
}

/** Connect the chart to the slider. Returns the function that redraws it for a budget. */
export function setupCurves(root, queue, slider, pick) {
  const plot = $('.dp-plot', root);
  const [marker, cross, tip] = ['.dp-marker', '.dp-cross', '.dp-tip'].map(name => $(name, plot));
  let current = slider.valueAsNumber;
  const place = (element, k) => (element.style.left = `${(100 * k) / queue.capacity}%`);

  function update(k = current) {
    current = k;
    place(marker, k);
    const values = queue.at(k);
    const chances = randomChances(queue.capacity, queue.late, k);
    const band = randomBand(chances);
    $('.dp-random', root).innerHTML =
      `A random list of <strong>${k}</strong> finds <strong>${band.low} to ${band.high}</strong>
      late orders in 95% of draws, ${number(values.random.hits)} on average.`;
    $('.dp-odds tbody', root).innerHTML = lists
      .map(
        key => `<tr><th scope="row">${names[key]}</th><td>${values[key].hits}</td>
      <td>${chanceText(chanceAtLeast(chances, values[key].hits))} of draws</td><td>${perLate(k, values[key].hits)}</td></tr>`,
      )
      .join('');
    const [a, b] = pick;
    const pair = queue.pair(k, a, b);
    $('.dp-paired', root).innerHTML =
      a === b
        ? 'Choose two different lists.'
        : `Only ${names[a].toLowerCase()} finds <strong>${pair.onlyA}</strong>, only ${names[b].toLowerCase()} finds
          <strong>${pair.onlyB}</strong>, both find <strong>${pair.both}</strong>. Exact paired test:
          <strong>${pText(pair.p)}</strong>${pair.p >= 0.05 ? '. This sample cannot settle which list is better' : ''}.`;
  }

  const budgetAt = event => {
    const box = plot.getBoundingClientRect();
    return Math.round(Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * queue.capacity);
  };
  plot.addEventListener('pointermove', event => {
    const k = budgetAt(event);
    const values = queue.at(k);
    const band = randomBand(randomChances(queue.capacity, queue.late, k));
    cross.hidden = tip.hidden = false;
    place(cross, k);
    place(tip, k);
    tip.classList.toggle('left', k > queue.capacity / 2);
    tip.innerHTML = `<b>${k} reviews</b>${lists
      .map(key => `<span data-list="${key}"><strong>${values[key].hits}</strong> ${esc(names[key])}</span>`)
      .join('')}<span data-list="random"><strong>${band.low}–${band.high}</strong> Random, 95%</span>`;
  });
  plot.addEventListener('pointerleave', () => (cross.hidden = tip.hidden = true));
  plot.addEventListener('click', event => {
    slider.value = budgetAt(event);
    slider.dispatchEvent(new Event('input'));
  });
  $$('[data-pick]', root).forEach(select =>
    select.addEventListener('change', () => {
      pick[Number(select.dataset.pick)] = select.value;
      update();
    }),
  );
  $('[data-act=copy]', root).addEventListener('click', event =>
    copyLink(event.target, shareLink(window.location, {capacity: current, lists: pick})),
  );
  return update;
}
