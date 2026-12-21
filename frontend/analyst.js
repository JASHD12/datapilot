/** The analyst page. */
import {answerMarkup, queueCapacity, timelineMarkup} from './analyst-answer.js?v=0.10.0-5c61732c';
import {ATTACKS, SHORTCUTS, planText, plannerNotice} from './analyst-examples.js?v=0.10.0-5c61732c';
import {copyLink, glyph, publicData, saved, showConnection} from './analyst-ui.js?v=0.10.0-5c61732c';
import {outcome, readJSON, validAnswer} from './api-client.js?v=0.10.0-5c61732c';
import {shareLink, waitForReady} from './live.js?v=0.10.0-5c61732c';
import {copyCode, PUBLIC_API} from './snippets.js?v=0.10.0-5c61732c';
import {drawQueue, emptyQueue} from './queue-panel.js?v=0.10.0-5c61732c';
import {reviewQueue} from './review-queue.js?v=0.10.0-5c61732c';
import {mountScorer} from './scorer.js?v=0.10.0-5c61732c';
import {startTour} from './tour.js?v=0.10.0-5c61732c';
import {esc, nearest} from './ui.js?v=0.10.0-5c61732c';

/**
 * Draw the question form, the answer, the review simulator and the order scorer.
 * @param {HTMLElement} root
 * @param {import('./types.d.ts').PageContext} context
 */
export function mount(root, {indicator, base, config, signal, share = {}}) {
  root.innerHTML = `<div class="dp-grid">
      <section class="dp-card dp-question" tabindex="-1" aria-label="Ask a question">
        <form id="analyst-form">
          <div class="dp-row"><h2 class="dp-title">${glyph('ask')}<label for="analyst-question">Ask DataPilot</label></h2>
          <select id="dp-examples" aria-label="Choose an example question" disabled><option>Example questions</option></select></div>
          <div class="dp-compose">
            <textarea id="analyst-question" name="question" rows="2" required maxlength="512" minlength="2"
              aria-describedby="dp-privacy" placeholder="How many orders were delivered late?">${esc(saved.question)}</textarea>
            <div class="dp-row dp-actions">
              <span class="dp-caption" id="dp-privacy">${glyph('lock')} Public data only. Omit personal details.</span>
              <button type="submit" class="button primary">${base ? 'Ask live' : 'Replay answer'} ${glyph('send')}</button>
            </div>
          </div>
          <div class="dp-suggestions" role="group" aria-label="Suggested questions">${SHORTCUTS.map(
            ([label, question], i) =>
              `<button type="button" data-shortcut="${i}" title="${esc(question)}" disabled>${esc(label)}</button>`,
          ).join('')}</div>
          <div id="dp-context" class="dp-context" hidden></div>
          <details class="dp-break"><summary>Try to break it</summary>
            <p class="dp-caption">These requests test how the analyst handles unsupported questions. Check where each
              one stops and whether any tools ran. The policy question has a saved refusal.</p>
            <div class="dp-attacks">${ATTACKS.map(
              ([label, text], i) =>
                `<button type="button" data-attack="${i}" title="${esc(text)}">${esc(label)}</button>`,
            ).join('')}</div>
            <p><a href="#demos?demo=break">Send all of them and compare the outcomes →</a></p>
          </details>
          <div class="dp-service-row">
            <div id="dp-service" class="dp-caption" role="status"></div>
            <button type="button" class="dp-link" id="dp-replay" hidden>View saved answer</button>
          </div>
          <p id="dp-planner" class="dp-caption dp-planner"></p>
        </form>
        <div id="dp-response"></div>
        <p id="dp-announce" class="sr-only" role="status"></p>
      </section>
    </div>
    <section class="dp-card dp-queue-panel" tabindex="-1" aria-label="Review capacity simulator" aria-busy="true"></section>
    <section class="dp-card dp-scorer" aria-label="Score an order"></section>
    <nav class="dp-links" aria-label="More analysis">
      <a href="#status">Service status →</a>
      <a href="#explore">Explore data →</a><a href="#models">Compare models →</a>
      <a href="#studies">Research studies →</a><a href="#ask">Workspace reports →</a>
      ${
        config.github_url && /^https:\/\/github\.com\//.test(config.github_url)
          ? `<a href="${esc(config.github_url)}" target="_blank" rel="noopener noreferrer">Source code ↗</a>`
          : ''
      }
    </nav>${publicData}`;
  const find = name => root.querySelector(name);
  const form = find('#analyst-form');
  const field = find('#analyst-question');
  const examples = find('#dp-examples');
  const suggestions = find('.dp-suggestions');
  const result = find('#dp-response');
  const service = find('#dp-service');
  const planner = find('#dp-planner');
  const announce = text => {
    find('#dp-announce').textContent = text;
  };
  const replay = find('#dp-replay');
  const submit = find('[type=submit]');
  const panel = find('.dp-queue-panel');
  let replays = [],
    questions = [],
    pending = false,
    requested = false;
  let apiVersion = '',
    previousPlan = null,
    waking = false,
    queued = null;
  const context = find('#dp-context');
  if (share.question) {
    field.value = saved.question = share.question;
    saved.answer = null;
  }
  if (Number.isInteger(share.capacity)) saved.capacity = share.capacity;
  if (share.lists) saved.lists = share.lists;
  function showContext() {
    context.hidden = !previousPlan;
    if (!previousPlan) return;
    context.innerHTML = `<span>Follow-ups use the previous plan · ${esc(planText(previousPlan))}</span>
      <button type="button" class="dp-link">Clear</button>`;
    context.querySelector('button').addEventListener('click', () => {
      previousPlan = null;
      showContext();
    });
  }
  function updatePin() {
    const pin = result.querySelector('.dp-pin');
    const k = queueCapacity(saved.answer?.response);
    if (!pin || !Number.isInteger(k)) return;
    pin.hidden = false;
    pin.textContent =
      k === saved.capacity
        ? `Answer for ${k} reviews · The slider changes the simulator only.`
        : `This answer is for ${k} reviews. The simulator now shows ${saved.capacity}.`;
  }
  function wireAnswer(item, isReplay) {
    const article = result.querySelector('.dp-answer');
    if (!article) return;
    updatePin();
    article.addEventListener('click', copyCode);
    article.querySelector('.dp-path').addEventListener('click', event => {
      const current = nearest(event, '[data-step]');
      if (!current) return;
      for (const button of article.querySelectorAll('[data-step]')) {
        button.setAttribute('aria-pressed', button === current);
        article.querySelector('#' + button.getAttribute('aria-controls')).hidden = button !== current;
      }
    });
    article.querySelector('.dp-close')?.addEventListener('click', event => {
      const choice = nearest(event, '[data-suggest]');
      if (!choice || pending) return;
      field.value = choice.dataset.suggest;
      resetResult();
      form.requestSubmit();
    });
    article.querySelector('[data-act=share]')?.addEventListener('click', event => {
      const link = shareLink(window.location, {
        question: item.question,
        language: match(questions)?.language || share.language,
        capacity: saved.capacity,
      });
      copyLink(event.target, link);
    });
    article.querySelector('[data-trace]')?.addEventListener('click', async event => {
      const button = event.target;
      try {
        const trace = await readJSON(base + '/v1/traces/' + button.dataset.trace, {signal, timeout: 6000});
        const stages = Object.fromEntries(
          (trace.spans || []).filter(s => s && s.name !== 'queue_wait').map(s => [s.name, s.ms]),
        );
        const queueMs = (trace.spans || []).find(s => s?.name === 'queue_wait')?.ms;
        button.parentElement.insertAdjacentHTML(
          'afterend',
          timelineMarkup({stages, queue_ms: queueMs}).replace('<details', '<details open'),
        );
        button.remove();
      } catch (error) {
        button.textContent = error.message;
      }
    });
    const feedback = article.querySelector('.dp-feedback-form');
    feedback?.addEventListener('submit', async event => {
      event.preventDefault();
      const data = new FormData(feedback);
      const include = data.get('include_question') === 'on';
      const status = feedback.querySelector('[role=status]');
      const body = {
        request_id: feedback.dataset.request,
        rating: data.get('rating'),
        include_question: include,
        ...(data.get('reason') && {reason: data.get('reason')}),
        ...(include && {question: item.question}),
      };
      try {
        await readJSON(base + '/v1/feedback', {signal, body, timeout: 8000});
        status.textContent = 'Thank you. Rating recorded.';
        feedback.querySelector('[type=submit]').disabled = true;
      } catch (error) {
        status.textContent = error.message;
      }
    });
    if (!isReplay && item.response.status === 'answered' && item.response.plan?.intents) {
      previousPlan = item.response.plan;
      showContext();
    }
  }
  async function checkVersion() {
    const info = await readJSON(base + '/v1/analyst/version', {signal, timeout: 8000});
    if (signal.aborted) return;
    if (!info.version || !info.model_version) throw new Error();
    apiVersion = ' · v' + info.version;
    if (requested && !waking) return;
    showConnection(indicator, 'API connected' + apiVersion);
    if (info.sql_sandbox === false) document.querySelector('[data-demo=tables]')?.setAttribute('hidden', '');
    const mismatch =
      config.version && info.version !== config.version
        ? ` · This page is v${config.version}; the API runs v${info.version}.`
        : '';
    planner.dataset.live = 'true';
    planner.textContent = plannerNotice(info.llm_mode || 'off', {rules: info.model_version});
    service.textContent =
      'Live API ready · ' +
      info.model_version +
      (info.llm_mode && info.llm_mode !== 'off' ? ' + LLM ' + info.llm_mode : '') +
      mismatch;
  }
  async function wake() {
    if (waking || signal.aborted) return;
    waking = true;
    showConnection(indicator, 'API waking', true);
    const ready = await waitForReady(base, {
      signal,
      onProgress: ({elapsed, limit}) => {
        if (!signal.aborted)
          service.textContent = `Waking the live API · ${Math.round(
            elapsed / 1000,
          )} s of up to ${Math.round(limit / 1000)} s. Saved answers stay available.`;
      },
    });
    if (signal.aborted) return;
    if (!ready) {
      waking = false;
      queued = null;
      showConnection(indicator, 'API unavailable', true);
      service.textContent = 'The live API did not wake within three minutes. Saved answers remain available.';
      return;
    }
    try {
      await checkVersion();
    } catch {
      /* Ready but version failed: the next request will report it. */
    }
    waking = false;
    if (queued && !pending) {
      field.value = queued;
      queued = null;
      form.requestSubmit();
    }
  }
  // Short messages share the answer's place; only they and a one-line summary of an answer are announced.
  function notify(text) {
    result.removeAttribute('aria-busy');
    result.textContent = text;
    announce(text);
  }
  const match = list => list.find(item => item.question === field.value.trim());
  const showSaved = () => {
    replay.hidden = !base || !match(replays) || pending || saved.answer?.replay === true;
  };

  function showAnswer(item, isReplay, syncCapacity = !isReplay) {
    const request = item.request || {question: item.question, ...(item.language && {language: item.language})};
    const url = (base || PUBLIC_API) + '/v1/analyst/ask';
    saved.answer = {question: item.question, response: item.response, replay: isReplay, request, url};
    result.innerHTML = answerMarkup(saved.answer);
    result.removeAttribute('aria-busy');
    wireAnswer(item, isReplay);
    showSaved();
    const capacity = queueCapacity(item.response);
    const slider = find('#dp-capacity');
    if (syncCapacity && Number.isInteger(capacity) && capacity >= 0 && capacity <= 400) {
      saved.capacity = capacity;
      if (slider) {
        slider.value = capacity;
        slider.dispatchEvent(new Event('input'));
      }
      updatePin();
    }
  }
  function showReplay() {
    const item = match(replays);
    if (item) showAnswer(item, true);
    else notify('No saved answer matches this question. Choose a recorded example from the menu.');
  }
  const shortcutIndex = button => questions.findIndex(item => item.question === SHORTCUTS[button.dataset.shortcut][1]);
  const syncShortcuts = () =>
    suggestions.querySelectorAll('button').forEach(button => {
      button.disabled = pending || shortcutIndex(button) < 0;
    });
  function setExamples(items) {
    questions = items;
    examples.replaceChildren(new Option('Example questions', ''));
    items.forEach((item, index) => examples.add(new Option(item.question, String(index))));
    examples.disabled = !items.length || pending;
    syncShortcuts();
    showSaved();
  }
  suggestions.addEventListener('click', event => {
    const button = nearest(event, '[data-shortcut]');
    if (button) chooseExample(shortcutIndex(button));
  });
  function resetResult() {
    queued = null;
    saved.question = field.value;
    saved.answer = null;
    notify('');
    showSaved();
  }
  function chooseExample(index) {
    if (pending) return;
    field.value = questions[index].question;
    examples.value = '';
    resetResult();
    if (match(replays)) showReplay();
    else field.focus();
  }
  examples.addEventListener('change', () => {
    if (examples.value) chooseExample(Number(examples.value));
  });
  field.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter' && !pending) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  field.addEventListener('input', resetResult);
  replay.addEventListener('click', showReplay);
  find('.dp-attacks').addEventListener('click', event => {
    const index = nearest(event, '[data-attack]')?.dataset.attack;
    if (index === undefined || pending) return;
    field.value = ATTACKS[Number(index)][1];
    resetResult();
    if ((!base || waking) && match(replays)) showReplay();
    else if (base) form.requestSubmit();
    else notify('No saved answer matches this test. Choose Saved refusal to inspect a recorded example.');
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (pending) return;
    const question = field.value.trim();
    if (question.length < 2) {
      notify('Enter a question first.');
      return;
    }
    if (!base) {
      showReplay();
      return;
    }
    const language = match(questions)?.language || share.language;
    if (waking) {
      queued = question;
      service.textContent = 'The API is waking. Your question will be sent once, as soon as it is ready.';
      return;
    }
    requested = true;
    pending = true;
    field.readOnly = submit.disabled = examples.disabled = true;
    syncShortcuts();
    result.setAttribute('aria-busy', 'true');
    showSaved();
    saved.answer = null;
    result.textContent = '';
    service.textContent = 'Asking the live service…';
    showConnection(indicator, 'Running');
    const slowNotice = setTimeout(() => {
      if (!signal.aborted) service.textContent = 'Waiting for the API. A sleeping service can take a moment to start.';
    }, 3500);
    const request = {
      question,
      ...(language && {language}),
      ...(previousPlan && {context: {previous_plan: previousPlan}}),
    };
    try {
      const response = await readJSON(base + '/v1/analyst/ask', {signal, timeout: 30000, body: request});
      if (signal.aborted) return;
      if (!validAnswer(response)) throw new Error('The API returned an incomplete answer.');
      const unavailable = response.status === 'unavailable';
      showConnection(indicator, unavailable ? 'Service unavailable' : 'API connected' + apiVersion, unavailable);
      service.textContent = unavailable
        ? (response.reason === 'timeout' ? 'The live analysis timed out.' : 'Live analysis unavailable.') +
          ' Retry or select a saved answer.'
        : 'Live API · ' + response.model_version;
      showAnswer({question, response, request}, false);
      announce(`${outcome[response.status]}. ${response.answer}`);
    } catch (error) {
      if (signal.aborted) return;
      showConnection(indicator, 'Live request failed', true);
      service.textContent = error.message + ' Retry the live request or choose a saved example.';
      if (/unavailable|reached|timed out/.test(error.message)) {
        queued = question;
        wake();
      }
    } finally {
      clearTimeout(slowNotice);
      pending = false;
      field.readOnly = submit.disabled = false;
      syncShortcuts();
      result.removeAttribute('aria-busy');
      examples.disabled = !questions.length;
      showSaved();
    }
  });

  if (saved.answer) {
    result.innerHTML = answerMarkup(saved.answer);
    wireAnswer(saved.answer, saved.answer.replay);
  } else if (!saved.question && !field.value) {
    result.setAttribute('aria-busy', 'true');
    result.textContent = 'Loading a saved answer…';
  }
  showConnection(indicator, base ? 'Checking API' : 'Static replay', !base);
  service.textContent = base
    ? 'Checking the live service…'
    : 'Static replay · Only exact saved examples are available. No question is sent.';
  readJSON('./analyst-replays.json', {signal})
    .then(data => {
      if (signal.aborted) return;
      replays = data.examples.filter(item => item.question && validAnswer(item.response));
      if (!replays.length) throw new Error();
      if (!questions.length) setExamples(replays);
      else setExamples([...questions, ...replays.filter(item => !questions.some(q => q.question === item.question))]);
      if (!saved.question && !requested && !field.value) {
        field.value = saved.question = replays[0].question;
        showReplay();
      } else if (share.question && !requested && !saved.answer && match(replays)) {
        showReplay();
      }
      showSaved();
    })
    .catch(() => {
      if (signal.aborted || requested) return;
      notify('');
      if (!base) {
        service.textContent = 'Static replay unavailable. The saved examples could not be loaded.';
        submit.disabled = true;
      }
    });
  // Until the live API reports its mode, the committed promotion record decides; no record means off.
  planner.textContent = plannerNotice('off', {});
  readJSON('./analyst-promotion.json', {signal, timeout: 6000})
    .catch(() => null)
    .then(record => {
      if (signal.aborted || planner.dataset.live) return;
      planner.textContent = plannerNotice(record?.promoted === true ? 'on' : 'off', {model: record?.model || ''});
    });
  if (base) {
    checkVersion().catch(() => {
      if (requested || signal.aborted) return;
      wake();
    });
    readJSON(base + '/v1/analyst/examples', {signal})
      .then(data => {
        if (signal.aborted || !Array.isArray(data.examples)) return;
        const live = data.examples.filter(item => typeof item.question === 'string');
        setExamples([...live, ...replays.filter(item => !live.some(q => q.question === item.question))]);
      })
      .catch(() => {
        /* The saved examples work independently of the API. */
      });
  }
  drawQueue(panel, emptyQueue);
  const data = Promise.all(
    ['olist-snapshot', 'olist-training-sample'].map(file => readJSON('./' + file + '.json', {signal})),
  );
  mountScorer(find('.dp-scorer'), {base, data, signal});
  data
    .then(([snapshot, sample]) => {
      if (signal.aborted) return;
      panel.removeAttribute('aria-busy');
      drawQueue(panel, reviewQueue(snapshot, sample));
      panel.querySelector('#dp-capacity').addEventListener('input', updatePin);
      // A link that only sets the capacity is about the simulator.
      if (Number.isInteger(share.capacity) && !share.question) panel.scrollIntoView({block: 'start'});
    })
    .catch(() => {
      if (signal.aborted) return;
      panel.removeAttribute('aria-busy');
      panel.textContent = 'The order sample or classifier is unavailable. Reload to try the simulation again.';
    });
  if (share.question && !saved.answer)
    service.textContent = 'Shared question loaded.' + (base ? ' Ask live to run it.' : '');
  if (share.tour) startTour({config});
}
