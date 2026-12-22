/** Live grounded answers from the hosted model, and the markup of one generated answer. */
import {render, state} from './state.js?v=0.10.0-5ea342dd';
import {semanticProgress} from './study-parts.js?v=0.10.0-5ea342dd';
import {$, button, details, download, empty, esc, number, panel, revealResult, toast} from './ui.js?v=0.10.0-5ea342dd';

let generationClient = null;

let generationRequestId = 0;

function generationSourceLink(value) {
  try {
    const url = new URL(value);
    const allowed =
      (url.hostname === 'github.com' && url.pathname.startsWith('/JASHD12/datapilot/')) ||
      (['www.kaggle.com', 'kaggle.com'].includes(url.hostname) && url.pathname.startsWith('/datasets/olistbr/'));
    return url.protocol === 'https:' && allowed ? url.href : null;
  } catch {
    return null;
  }
}

export function generationContexts(data, run) {
  if (Array.isArray(run?.contexts)) return run.contexts;
  return (run?.context_ids || []).map((id, index) => ({
    ...(data.passages || []).find(item => item.id === id),
    id,
    citation: `S${index + 1}`,
  }));
}

export function generationEvidence(contexts, prefix) {
  if (!contexts?.length)
    return empty(
      'No source excerpts supplied',
      'The plain baseline receives only the question. A retrieval rejection also supplies no excerpts.',
    );
  return `<div class="generation-evidence">${contexts
    .map((item, index) => {
      const url = generationSourceLink(item.source_url);
      return `<article class="generation-source" id="${esc(prefix)}-${index + 1}"><div
        class="generation-source-head"><span class="tag">${esc(item.citation || `S${index + 1}`)}</span><h4>${esc(
          item.title || item.section || 'Source excerpt',
        )}</h4></div><p>${esc(
          item.text || 'Excerpt text is not present in this artifact.',
        )}</p><div class="search-result-meta">${esc(item.source || item.id || '')} · ${esc(item.section || '')}${
          url ? ` · <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Read source ↗</a>` : ''
        }</div></article>`;
    })
    .join('')}</div>`;
}

export function generationOutput(run, title, raw = false) {
  const value = raw ? run?.raw_answer : run?.answer;
  return `<section class="generation-answer"><div class="eyebrow">${esc(title)}</div><div class="generation-answer-text">${esc(
    typeof value === 'string' && value.length ? value : 'No answer text was recorded.',
  )}</div></section>`;
}

export function liveGenerationPanel(data) {
  const live = state.generation,
    loading = live.status === 'loading',
    busy = loading || live.pending;
  const ready = live.status === 'ready',
    output = live.result;
  const status = loading
    ? live.progress || 'Checking the live service…'
    : live.pending
      ? live.progress || 'Cloudflare is retrieving sources and generating an answer…'
      : ready
        ? 'Live demo connected. Generate a question to call the hosted model.'
        : live.progress || 'Connect to check whether the live demo is available.';
  return panel(
    'Try a new grounded answer',
    'Generate from the same public source library, then inspect what the checks accept or block.',
    `<p class="study-caption">${esc(
      data.model?.display_name || data.model?.id || 'The language model',
    )} runs on <strong>Cloudflare Workers AI</strong>. Clicking <strong>Generate with sources</strong> sends your
      question to Cloudflare for processing with the public demonstration passages. Use questions about this sample; do not
  enter personal or confidential information. The shared free daily allowance can run out. Saved results remain readable
  when live generation is unavailable.</p><div class="study-actions">${button(
    'load-generation',
    ready ? 'Check connection again' : loading ? 'Checking connection…' : 'Connect to live demo',
    true,
    busy ? 'disabled' : '',
  )}${
    busy ? button('cancel-generation', 'Stop waiting') : ''
  }</div><p class="semantic-status" id="generation-status" role="status">${esc(status)}</p>${
    live.error
      ? `<p class="sample-error" role="alert">${esc(live.error)} Reconnect to retry when the service is available. A
          service error is not a model refusal. Saved results remain available.</p>`
      : ''
  }<form data-form="grounded-generation" class="generation-form"><div class="field"><label
      for="generation-query">QUESTION · ENGLISH · PUBLIC DEMONSTRATION</label><textarea id="generation-query" name="question"
  minlength="2" maxlength="1000" required ${busy ? 'disabled' : ''}
  placeholder="Why can accuracy be misleading for late delivery?">${esc(live.query)}</textarea></div><div
  class="generation-form-bottom"><p class="study-caption">Answers are experimental. Citation-format checks do not verify
  the truth of a claim.</p><button class="button primary" ${!ready || busy ? 'disabled' : ''}>Generate with
  sources</button></div><div class="generation-suggestions"><button type="button" data-action="generation-example"
  data-example="supported" ${busy ? 'disabled' : ''}>Try a supported question ↗</button><button type="button"
  data-action="generation-example"
 data-example="unsupported" ${busy ? 'disabled' : ''}>Try an unsupported question ↗</button></div></form>${
   output
     ? `<div class="semantic-result" id="generation-result" tabindex="-1"><div class="study-hit-heading"><div><div
       class="eyebrow">LIVE HOSTED GENERATION</div><h3>${
         output.status === 'accepted'
           ? 'Passed citation-format checks'
           : output.status === 'abstained'
             ? 'Model reported insufficient evidence'
             : 'Generated draft withheld'
       }</h3></div><span class="tag ${
         output.status === 'accepted' ? '' : 'amber'
       }">${esc(output.status || 'UNKNOWN')}</span></div><p class="study-caption">Hosted generation call: ${number(
         output.timings?.generation_ms / 1000,
         2,
       )} s · server processing: ${number(output.timings?.total_ms / 1000, 2)} s. ${
         live.retrieval
           ? `Retrieval: ${number(live.retrieval.retrieval_ms, 2)} ms. ${
               live.retrieval.abstained
                 ? 'Retrieval supplied no excerpts because the question was below its threshold.'
                 : ''
             }`
           : ''
       } This live run is separate from the saved evaluation.</p>${generationOutput(output, 'ANSWER SHOWN TO THE VISITOR')}${details(
         'Raw model output — unverified draft',
         output.raw_answer,
       )}${details(
         'Citation-format checks — not factual verification',
         output.checks,
       )}${generationEvidence(output.contexts || [], 'generation-live-source')}${details(
         'Model, timing and retrieval record',
         {
           model: output.model,
           prompt_version: output.prompt_version,
           service: live.modelInfo,
           timings: output.timings,
           usage: output.usage,
           completion: output.completion,
           retrieval: live.retrieval,
         },
       )}<div class="study-actions">${button('download-live-generation', 'Download this run JSON')}</div></div>`
     : ''
 }`,
    'OPT-IN / CLOUDFLARE HOSTED',
  );
}

function updateGenerationProgress(value, requestId) {
  if (requestId !== generationRequestId) return;
  state.generation.progress = semanticProgress(value);
  const status = $('#generation-status');
  if (status) status.textContent = state.generation.progress;
}

export async function loadGeneration() {
  if (state.generation.status === 'loading' || state.generation.pending) return;
  const id = ++generationRequestId;
  generationClient?.dispose();
  generationClient = null;
  state.generation = {
    ...state.generation,
    status: 'loading',
    progress: 'Checking the live service…',
    error: null,
    result: null,
    retrieval: null,
    modelInfo: null,
  };
  render();
  let timer;
  try {
    const module = await import('./generation.js?v=0.10.0-5ea342dd');
    if (id !== generationRequestId) return;
    generationClient = new module.GenerationClient();
    const info = await Promise.race([
      generationClient.load(progress => updateGenerationProgress(progress, id)),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error('The service check exceeded 15 seconds.')), 15000);
      }),
    ]);
    if (id !== generationRequestId) return;
    state.generation = {
      ...state.generation,
      status: 'ready',
      progress: 'Live demo connected. Generating sends your question to Cloudflare.',
      modelInfo: info,
    };
    toast('Live demo connected. Try a question about the public sources.');
  } catch (error) {
    if (id === generationRequestId) {
      generationClient?.cancel();
      generationClient = null;
      state.generation = {
        ...state.generation,
        status: 'error',
        error: error.message || 'The live service could not be reached.',
        pending: false,
        result: null,
        retrieval: null,
      };
    }
  } finally {
    clearTimeout(timer);
    if (id === generationRequestId && state.route === 'studies' && state.studyTab === 'generation') render();
  }
}

export function cancelGeneration(shouldRender = true) {
  generationRequestId += 1;
  generationClient?.cancel();
  generationClient = null;
  state.generation = {
    ...state.generation,
    status: 'idle',
    pending: false,
    progress: 'Stopped waiting. A request already sent may still finish on Cloudflare. Reconnect to try again.',
    error: null,
    result: null,
    retrieval: null,
    modelInfo: null,
  };
  if (shouldRender) render();
}

export async function runGeneration(data) {
  if (state.generation.status !== 'ready' || !generationClient)
    return toast('Connect to the live demo before generating an answer.');
  if (state.generation.pending) return;
  const question = String(data.question || '').trim();
  if (question.length < 2 || question.length > 1000)
    return toast('Enter a question between 2 and 1,000 characters.', true);
  const id = ++generationRequestId;
  state.generation = {
    ...state.generation,
    query: question,
    pending: true,
    progress: 'Sending the question to Cloudflare for retrieval and generation…',
    error: null,
    result: null,
    retrieval: null,
  };
  render();
  let timer;
  try {
    const result = await Promise.race([
      generationClient.generate(question, [], 'grounded', progress => updateGenerationProgress(progress, id)),
      new Promise((_, reject) => {
        timer = setTimeout(
          () => reject(new Error('No answer arrived within one minute. The remote request may still finish.')),
          60000,
        );
      }),
    ]);
    if (id !== generationRequestId) return;
    state.generation.result = result;
    state.generation.retrieval = result.retrieval || null;
  } catch (error) {
    if (id === generationRequestId) {
      generationClient?.cancel();
      generationClient = null;
      state.generation = {
        ...state.generation,
        status: 'error',
        error: error.message || 'The answer could not be generated.',
        result: null,
      };
    }
  } finally {
    clearTimeout(timer);
    if (id === generationRequestId) {
      state.generation.pending = false;
      if (state.route === 'studies' && state.studyTab === 'generation') {
        render();
        if (state.generation.result) revealResult('generation-result');
      }
    }
  }
}

export function downloadLiveGeneration() {
  if (!state.generation.result) return;
  const body = {
    question: state.generation.query,
    run: state.generation.result,
    retrieval: state.generation.retrieval,
    review: null,
    annotation_status: 'not_human_reviewed',
    scope:
      'A live Cloudflare-hosted run, separate from the saved evaluation. Citation-format checks do not establish factual support.',
  };
  download(new Blob([JSON.stringify(body, null, 2)], {type: 'application/json'}), 'datapilot-live-generation.json');
}

export function showExample(target) {
  if (busy()) return;
  const query =
    target.dataset.example === 'unsupported'
      ? "What is Olist's current refund policy?"
      : 'What does mean absolute error measure?';
  state.generation = {...state.generation, query, result: null, retrieval: null};
  render();
  $('#generation-query')?.focus();
}

export const busy = () => state.generation.pending || state.generation.status === 'loading';
