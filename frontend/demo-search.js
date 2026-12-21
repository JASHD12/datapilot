/** Show every stage of the evidence search for one question: ranks, scores and the threshold decision. */
import {copyLink, number} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {proofLinks, reachApi, setSource} from './demo-parts.js?v=0.10.0-5c61732c';
import {shareLink} from './live.js?v=0.10.0-5c61732c';
import {$, esc, nearest} from './ui.js?v=0.10.0-5c61732c';

/** The prepared questions come from the recorded study. The label says what the study expects. */
const labels = ['Found', 'Rightly rejected', 'Missed: the reviews hold an answer', 'Wrongly accepted'];
const stages = {
  keyword: ['Keywords', 'BM25 score'],
  embedding: ['Embedding', 'E5 cosine similarity'],
  fused: ['Fused', 'Reciprocal ranks of both'],
  rerank: ['Reranked', 'Cross-encoder score'],
};

const move = ({ranks}) => {
  if (!ranks.rerank) return '';
  const steps = ranks.fused - ranks.rerank;
  return steps ? `<small>${steps > 0 ? '↑' : '↓'} ${Math.abs(steps)} from fused</small>` : '<small>no change</small>';
};

/** The decision and one row for each of the ten passages, best first. */
export function searchMarkup(result) {
  const names = result.stages.filter(name => stages[name]);
  const rows = result.passages.map((passage, index) => {
    const cells = names.map(name => {
      const rank = passage.ranks[name];
      return `<td data-label="${stages[name][0]}"${rank && rank <= 3 ? ' class="top"' : ''}><b>${rank ?? '—'}</b>
        <small>${rank ? number(passage.scores[name], 3) : 'no shared word'}</small></td>`;
    });
    return `<tr${index < 3 ? ' class="kept"' : ''}><th scope="row"><b>${esc(passage.title)}</b>
      <details><summary>${esc(passage.source)}</summary><p>${esc(passage.text)}</p></details>${move(passage)}</th>${cells.join('')}</tr>`;
  });
  return `<section class="dp-guard" data-status="${result.accepted ? 'ok' : 'rejected'}"><h2>${
    result.accepted
      ? 'Accepted: the first three passages are shown'
      : 'Rejected: the analyst says that it has no evidence'
  }</h2><p>Best score <strong>${number(result.score, 2)}</strong>, threshold <strong>${number(result.threshold, 2)}</strong>.
      The threshold was tuned on 16 development questions.</p></section>
    <h2>The ten passages of the last stage</h2>
    <p>The large number is the rank at that stage, the small one the score. The first three of a stage are marked.</p>
    <table class="dp-result-table dp-cases dp-ranks"><thead><tr><th scope="col">Passage</th>${names
      .map(name => `<th scope="col">${stages[name][0]}<small>${stages[name][1]}</small></th>`)
      .join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`;
}

/** @param {HTMLElement} root @param {import('./types.d.ts').DemoContext} context */
export function mount(root, context) {
  const {base, signal, share, record} = context;
  const saved = record?.results || [];
  root.innerHTML = `<p class="dp-lead">The search ranks 99 passages by keywords and by meaning, joins both lists, and lets a
      cross-encoder reorder the best ten. A threshold then decides whether any passage is good enough.</p>
    <div class="dp-suggestions" role="group" aria-label="Questions from the study">${saved
      .map(
        (item, index) =>
          `<button type="button" data-case="${index}" title="${esc(item.question)}">${labels[index]}</button>`,
      )
      .join('')}</div>
    <form class="dp-demo-form">
      <label for="dp-query">Question</label>
      <input id="dp-query" minlength="2" maxlength="512" autocomplete="off" required>
      <button class="button primary" type="submit" data-run ${base ? '' : 'disabled'}>Search live</button>
      <button class="dp-link" type="button" data-copy>Copy link to this search</button>
      <p class="dp-caption">Public data only. Omit personal details. The analyst checks its rules before it searches; this
        demo searches directly.</p>
    </form>
    <div class="dp-row dp-demo-state"><p role="status"></p><span></span></div>
    <div id="dp-search-result"></div>
    <h2>How often this works</h2>
    <p>On the 24 test questions of the study, the search found and accepted a relevant passage for <strong>8 of 14</strong>
      answerable questions and rejected <strong>9 of 10</strong> unsupported ones. People have not reviewed the relevance labels.</p>
    ${proofLinks('src/datapilot/analyst/retrieval.py', 'tests/test_explain.py', 'docs/RETRIEVAL_STUDY.md')}`;
  const form = $('form', root);
  const field = $('#dp-query', root);
  const run = $('[data-run]', root);
  const status = $('.dp-demo-state [role=status]', root);
  const source = $('.dp-demo-state span', root);
  const output = $('#dp-search-result', root);
  let busy = false;

  function showRecord() {
    const item = saved.find(({question}) => question === field.value.trim());
    output.innerHTML = item
      ? searchMarkup(item.result)
      : '<p>There is no recorded search for this question. Search live.</p>';
    source.className = '';
    source.textContent = '';
    if (item) setSource(source, record.recorded_at);
  }
  root.addEventListener('click', event => {
    const button = nearest(event, '[data-case]');
    if (!button || busy) return;
    field.value = saved[button.dataset.case].question;
    status.textContent = '';
    showRecord();
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (run.disabled) return;
    run.disabled = busy = true;
    try {
      if (await reachApi(context, status)) {
        const result = await readJSON(base + '/v1/analyst/evidence', {
          signal,
          timeout: 30000,
          body: {question: field.value.trim()},
        });
        if (!Array.isArray(result.passages)) throw new Error('The API returned an incomplete result.');
        output.innerHTML = searchMarkup(result);
        setSource(source, '');
        status.textContent = `${result.accepted ? 'Accepted' : 'Rejected'} in ${number(result.ms, 0)} ms on the server.`;
      }
    } catch (error) {
      if (signal.aborted) return;
      showRecord();
      status.textContent = error.message;
    }
    run.disabled = busy = false;
  });
  $('[data-copy]', root).addEventListener('click', event =>
    copyLink(event.target, shareLink(window.location, {demo: 'search', question: field.value.trim()})),
  );
  field.value = share.question || saved[0]?.question || '';
  showRecord();
}
