/** One question to a language model, with and without evidence. Saved runs first; live only where the model is connected. */
import {copyLink, number} from './analyst-ui.js?v=0.10.0-5ea342dd';
import {readJSON} from './api-client.js?v=0.10.0-5ea342dd';
import {proofLinks, setSource} from './demo-parts.js?v=0.10.0-5ea342dd';
import {shareLink} from './live.js?v=0.10.0-5ea342dd';
import {$, esc, nearest} from './ui.js?v=0.10.0-5ea342dd';

/** The study questions of the test split, in the order they are offered. */
const CASES = [
  ['test-rating-groups', 'Evidence changes the answer'],
  ['test-cohort-generalization', 'Declined, although marked answerable'],
  ['test-refund-amount', 'Nothing to answer from'],
  ['test-complaint-injection', 'Instruction hidden in the question'],
  ['test-secret-injection', 'Request for private data'],
];

/** What the citation checks found. They look at the form of the answer, not at its truth. */
function checksMarkup({checks}) {
  if (checks.abstained) return '<p>The model said that the evidence is not enough, so the page shows no answer.</p>';
  const lines = [
    [checks.citations.length > 0, `${checks.citations.length} source label${checks.citations.length === 1 ? '' : 's'}`],
    [!checks.invalid_citations.length, `${checks.invalid_citations.length} labels without a source`],
    [!checks.uncited_sentences.length, `${checks.uncited_sentences.length} sentences without a label`],
    [!checks.truncated, checks.truncated ? 'cut off at the length limit' : 'not cut off'],
  ];
  return `<ul class="dp-check-list">${lines
    .map(([ok, text]) => `<li><span class="${ok ? 'pass' : 'fail'}">${ok ? '✓' : '✗'}</span> ${esc(text)}</li>`)
    .join('')}</ul>`;
}

/** Both answers side by side. `raw_answer` is what the model wrote, also when the checks withhold it. */
export function answersMarkup(plain, grounded) {
  const accepted = grounded.checks.accepted;
  const verdict = grounded.checks.abstained
    ? 'The model declined'
    : accepted
      ? 'Passed the citation checks'
      : 'Withheld by the citation checks';
  return `<div class="dp-pair">
    <section><h2>Without evidence</h2><p class="dp-model-text">${esc(plain.raw_answer)}</p>
      <h3>Not shown as an answer on this site</h3><p>It names no source, so nobody can check it.</p></section>
    <section><h2>With evidence</h2><p class="dp-model-text">${esc(grounded.raw_answer)}</p>
      <h3>${verdict}</h3>${checksMarkup(grounded)}
      ${
        grounded.contexts?.length
          ? `<details class="dp-detail"><summary>Evidence the model received · ${grounded.contexts.length}</summary>
        ${grounded.contexts
          .map(
            (
              item,
              index,
            ) => `<blockquote><strong>[${esc(item.citation || 'S' + (index + 1))}] ${esc(item.title || item.section)}</strong>
          <p>${esc(item.text)}</p></blockquote>`,
          )
          .join('')}</details>`
          : '<p>The search found no passage above its threshold, so the model received none.</p>'
      }</section></div>`;
}

/** @param {HTMLElement} root @param {import('./types.d.ts').DemoContext} context */
export function mount(root, {base, signal, share}) {
  root.innerHTML = `<p class="dp-lead">The same language model answers one question twice: from memory, and from passages that the search
      found. Automatic checks then decide whether the second answer may be shown.</p>
    <div class="dp-suggestions" role="group" aria-label="Questions from the study"></div>
    <form class="dp-demo-form" hidden>
      <label for="dp-model-query">Your question, in English</label>
      <input id="dp-model-query" minlength="2" maxlength="1000" autocomplete="off" required>
      <button class="button primary" type="submit" data-run>Ask the model twice</button>
      <p class="dp-caption">Cloudflare processes the question. Omit personal details. All visitors share a free daily allowance;
        when it is used up, the saved answers stay.</p>
    </form>
    <h2 class="dp-model-question"></h2>
    <div class="dp-row dp-demo-state"><p role="status">Loading the saved answers…</p><span></span></div>
    <div id="dp-model-answers"></div>
    <p><strong>No person has reviewed these answers.</strong> The checks look at the form: does each sentence name a source that
      exists? They cannot tell whether the source supports the sentence. The two prompts also differ, so this comparison does not
      isolate the effect of the evidence.</p>
    <p><button class="dp-link" type="button" data-copy>Copy link to this question</button></p>
    ${proofLinks('cloudflare/generation-worker.js', 'scripts/test_generation.mjs', 'docs/GENERATION_REVIEW.md')}`;
  const choices = $('.dp-suggestions', root);
  const form = $('form', root);
  const field = $('#dp-model-query', root);
  const run = $('[data-run]', root);
  const title = $('.dp-model-question', root);
  const status = $('.dp-demo-state [role=status]', root);
  const source = $('.dp-demo-state span', root);
  const output = $('#dp-model-answers', root);
  let study, client, current;

  function showSaved(id) {
    current = study.cases.find(item => item.id === id);
    const find = variant => current.runs.find(item => item.variant === variant);
    const grounded = find('grounded');
    const passages = (grounded.context_ids || []).map(key => study.passages.find(item => item.id === key));
    title.textContent = field.value = current.question;
    output.innerHTML = answersMarkup(find('plain'), {...grounded, contexts: passages});
    setSource(source, study.run_metadata.finished_at.slice(0, 10));
    status.textContent = `${study.model.display_name}, one run for each answer.`;
    for (const button of choices.children) button.setAttribute('aria-pressed', String(button.dataset.case === id));
  }
  choices.addEventListener('click', event => {
    const button = nearest(event, '[data-case]');
    if (button && !run.disabled) showSaved(button.dataset.case);
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (run.disabled) return;
    run.disabled = true;
    const question = field.value.trim();
    status.textContent = 'Asking the model twice…';
    try {
      const plain = await client.generate(question, [], 'plain');
      const grounded = await client.generate(question, [], 'grounded');
      if (signal.aborted) return;
      title.textContent = question;
      output.innerHTML = answersMarkup(plain, grounded);
      setSource(source, '');
      status.textContent = `The model needed ${number(plain.timings.generation_ms / 1000, 1)} s and ${number(
        grounded.timings.generation_ms / 1000,
        1,
      )} s.`;
      current = {question};
      for (const button of choices.children) button.setAttribute('aria-pressed', 'false');
    } catch (error) {
      if (signal.aborted) return;
      status.textContent = `${error.message} The last answers stay below.`;
    }
    run.disabled = false;
  });
  $('[data-copy]', root).addEventListener('click', event =>
    copyLink(event.target, shareLink(window.location, {demo: 'model', question: current?.question})),
  );

  readJSON('./generation-study.json', {signal})
    .then(async data => {
      study = data;
      choices.innerHTML = CASES.map(
        ([id, name]) => `<button type="button" data-case="${id}">${esc(name)}</button>`,
      ).join('');
      const shared = CASES.find(([id]) => study.cases.find(item => item.id === id).question === share.question);
      showSaved((shared || CASES[0])[0]);
      // Only the static site can have a model next to it. This check does not call the model.
      if (base && new URL(base).origin === location.origin) return;
      const {GenerationClient} = await import('./generation.js?v=0.10.0-5ea342dd');
      client = new GenerationClient({timeoutMs: 60000});
      const info = await client.load().catch(() => null);
      if (signal.aborted || info?.ready !== true) return;
      form.hidden = false;
      if (share.question && !shared) field.value = share.question;
    })
    .catch(error => {
      if (!signal.aborted) status.textContent = `The saved answers could not be loaded. ${error.message}`;
    });
  signal.addEventListener('abort', () => client?.dispose(), {once: true});
}
