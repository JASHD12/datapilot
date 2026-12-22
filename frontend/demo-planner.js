/** Browse the 300 recorded test questions of the planner study: what the rules and the fine-tuned model planned. */
import {copyLink, number} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {proofLinks, setSource} from './demo-parts.js?v=0.10.0-5c61732c';
import {shareLink} from './live.js?v=0.10.0-5c61732c';
import {$, esc, nearest} from './ui.js?v=0.10.0-5c61732c';

const groups = {
  model: 'Only the fine-tuned model right',
  rules: 'Only the rules right',
  neither: 'Neither right',
  both: 'Both right',
};
const PAGE = 8;

export const groupOf = ({right}) =>
  right.rules ? (right.model ? 'both' : 'rules') : right.model ? 'model' : 'neither';

/** A plan as words. Text that is not a valid plan is shown as the model wrote it. */
export function planWords(plan) {
  if (typeof plan === 'string') return `<span class="fail">Not a valid plan</span> <code>${esc(plan)}</code>`;
  const values = [
    plan.capacity !== undefined ? `capacity ${plan.capacity}` : '',
    plan.metric ? plan.metric : '',
  ].filter(Boolean);
  return `<b>${esc(plan.intents.join(' + '))}</b>${values.length ? ` <small>${esc(values.join(', '))}</small>` : ''}`;
}

const verdict = ok => `<span class="${ok ? 'pass' : 'fail'}">${ok ? '✓ Right' : '✗ Wrong'}</span>`;

export const caseMarkup = item => `<tr><th scope="row">${esc(item.question)}<small>${esc(item.family)}</small></th>
  <td data-label="Expected">${planWords(item.expected)}</td>
  <td data-label="Rules">${verdict(item.right.rules)} ${planWords(item.rules)}</td>
  <td data-label="Fine-tuned model">${verdict(item.right.model)} ${planWords(item.model)}</td></tr>`;

/** Right answers of both planners in each question family, the largest differences first. */
export function familyRows(cases) {
  /** @type {Map<string, {family: string, n: number, rules: number, model: number}>} */
  const rows = new Map();
  for (const {family, right} of cases) {
    const row = rows.get(family) || {family, n: 0, rules: 0, model: 0};
    row.n += 1;
    row.rules += Number(right.rules);
    row.model += Number(right.model);
    rows.set(family, row);
  }
  return [...rows.values()].sort((a, b) => a.rules - a.model - (b.rules - b.model) || a.family.localeCompare(b.family));
}

/** @param {HTMLElement} root @param {import('./types.d.ts').DemoContext} context */
export function mount(root, {signal, share}) {
  root.innerHTML = `<p class="dp-lead">A small language model was fine-tuned to choose the tools, then compared with hand-written rules on
      300 synthetic questions. The rules won overall. Here is where each one fails.</p>
    <div class="dp-row dp-demo-state"><p role="status">Loading the recorded predictions…</p><span></span></div>
    <div class="dp-planner-cases" hidden>
      <div class="dp-suggestions" role="group" aria-label="Which planner was right"></div>
      <form class="dp-demo-form"><label for="dp-family">Question family</label><select id="dp-family"></select>
        <button class="dp-link" type="button" data-copy>Copy link to this view</button></form>
      <p class="dp-caption" role="status" id="dp-shown"></p>
      <table class="dp-result-table dp-cases"><thead><tr><th scope="col">Question</th><th scope="col">Expected plan</th>
        <th scope="col">Rules</th><th scope="col">Fine-tuned model</th></tr></thead><tbody></tbody></table>
      <button class="button" type="button" data-more>Show more</button>
      <h2>Right plans in each question family</h2>
      <p>The family names come from the generated test set. A family that one planner always misses points to a missing rule or
        to a gap in the training questions.</p>
      <div id="dp-families"></div>
    </div>
    <p>The questions come from templates, so they are cleaner than real ones. On the
      <a href="#evaluations">separate golden test questions</a> the same rules were right for 54.0%.</p>
    ${proofLinks('training/evaluate.py', 'tests/test_planner_training.py', 'docs/PLANNER_MODEL.md')}`;
  const panel = $('.dp-planner-cases', root);
  const status = $('.dp-demo-state [role=status]', root);
  const choices = $('.dp-suggestions', root);
  const family = $('#dp-family', root);
  const body = $('tbody', root);
  const more = $('[data-more]', root);
  let cases = [];
  let group = groups[share.show] ? share.show : 'model';
  let limit = PAGE;

  function draw() {
    const inFamily = cases.filter(item => !family.value || item.family === family.value);
    const shown = inFamily.filter(item => groupOf(item) === group);
    choices.innerHTML = Object.entries(groups)
      .map(
        ([key, name]) => `<button type="button" data-group="${key}" aria-pressed="${key === group}">${name} ·
          ${inFamily.filter(item => groupOf(item) === key).length}</button>`,
      )
      .join('');
    body.innerHTML = shown.slice(0, limit).map(caseMarkup).join('');
    $('#dp-shown', root).textContent = shown.length
      ? `${Math.min(limit, shown.length)} of ${shown.length} questions shown.`
      : 'No question matches both choices.';
    more.hidden = shown.length <= limit;
  }
  choices.addEventListener('click', event => {
    const button = nearest(event, '[data-group]');
    if (!button) return;
    group = button.dataset.group;
    limit = PAGE;
    draw();
    $(`[data-group=${group}]`, root).focus();
  });
  family.addEventListener('change', () => {
    limit = PAGE;
    draw();
  });
  more.addEventListener('click', () => {
    const next = body.rows.length;
    limit += PAGE;
    draw();
    // Keep the keyboard position when the button moves or goes away.
    body.rows[next].tabIndex = -1;
    body.rows[next].focus();
  });
  $('[data-copy]', root).addEventListener('click', event =>
    copyLink(event.target, shareLink(window.location, {demo: 'planner', show: group, family: family.value})),
  );
  readJSON('./planner-errors.json', {signal})
    .then(data => {
      cases = data.cases;
      const rows = familyRows(cases);
      family.innerHTML = `<option value="">All families</option>${rows
        .map(row => row.family)
        .sort()
        .map(name => `<option>${esc(name)}</option>`)
        .join('')}`;
      if (rows.some(row => row.family === share.family)) family.value = share.family;
      $('#dp-families', root).innerHTML =
        `<table class="dp-result-table dp-families"><thead><tr><th scope="col">Family</th>
        <th scope="col">Rules</th><th scope="col">Fine-tuned</th></tr></thead><tbody>${rows
          .map(
            row => `<tr><th scope="row">${esc(row.family).replace(/[.+_]/g, '$&<wbr>')}</th><td>${row.rules} of ${row.n}</td>
          <td>${row.model} of ${row.n}</td></tr>`,
          )
          .join('')}</tbody></table>`;
      const {both, rules, model} = data.counts;
      status.innerHTML = `Rules: <strong>${number(both + rules)}</strong> of ${cases.length} plans exact. Fine-tuned model:
        <strong>${number(both + model)}</strong>.`;
      setSource($('.dp-demo-state span', root), data.recorded_at);
      panel.hidden = false;
      draw();
    })
    .catch(error => {
      if (!signal.aborted) status.textContent = `The recorded predictions could not be loaded. ${error.message}`;
    });
}
