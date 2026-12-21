/** A five-step guided tour that drives the real interface. State lives in sessionStorage only. */
import {$, $$, esc, nearest} from './ui.js?v=0.7.0-7c5aa6f1';

const KEY = 'datapilot-tour-step';

async function waitFor(selector, timeout = 8000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    const element = document.querySelector(selector);
    if (element) return element;
    await new Promise(resolve => setTimeout(resolve, 80));
  }
  return null;
}

async function onAnalyst() {
  if (!location.hash.startsWith('#analyst') && location.hash) location.hash = '#analyst';
  return waitFor('#analyst-form');
}

function openRecording(question) {
  return onAnalyst().then(async form => {
    if (!form) return;
    const example = await waitFor(`.dp-suggestions button[title="${question}"]`);
    example?.click();
    const answer = await waitFor('.dp-answer[data-answer-mode="replay"]');
    answer?.scrollIntoView({block: 'start'});
  });
}

export const STEPS = [
  {
    title: 'See the recorded answer',
    text:
      'This saved run ranks 40 orders. The answer cites the historical sample. You can try your own question when ' +
      'the live API is ready.',
    files: ['src/datapilot/analyst/engine.py', 'src/datapilot/analyst/planner.py'],
    run: () => openRecording('What happens if we review 40 orders?'),
  },
  {
    title: 'Inspect the tool trace',
    text: 'The trace shows the tool, its arguments, the SQL and the bound parameters. The question text never reaches the SQL.',
    files: ['src/datapilot/analyst/tools.py'],
    run: async () => {
      if (!document.querySelector('.dp-answer [data-step="3"]'))
        await openRecording('What happens if we review 40 orders?');
      const summary = await waitFor('.dp-answer details summary');
      const all = $$('.dp-answer details');
      const details = all.find(d => /Tool trace/.test(d.textContent));
      if (details) {
        details.open = true;
        details.scrollIntoView({block: 'center'});
      } else summary?.click();
    },
  },
  {
    title: 'Change the review capacity',
    text:
      'The simulator now reviews 80 orders. Compare the shortest promise with the logistic model. The saved answer ' +
      'still describes 40 reviews.',
    files: ['frontend/review-queue.js', 'docs/BENCHMARKS.md'],
    run: async () => {
      await onAnalyst();
      (await waitFor('[data-count="80"]'))?.click();
      document.querySelector('.dp-queue-panel')?.scrollIntoView({block: 'start'});
    },
  },
  {
    title: 'Inspect a refusal',
    text: 'A refund policy is outside the historical dataset. Inspect the recorded blocklist decision. The analyst ran no tools.',
    files: ['src/datapilot/analyst/planner.py', 'docs/THREAT_MODEL.md'],
    run: () => openRecording('What is the refund policy?'),
  },
  {
    title: 'Check evaluations and status',
    text: 'Recorded regression checks, planner and retrieval benchmarks, and the live service counters.',
    files: ['scripts/evaluate_analyst.py', 'docs/SLO.md'],
    run: async () => {
      location.hash = '#evaluations';
    },
  },
];

/** @param {{config?: import('./types.d.ts').SiteConfig, steps?: typeof STEPS}} [options] */
export function startTour({config = {}, steps = STEPS} = {}) {
  document.querySelector('.dp-tour')?.remove();
  let index = Math.min(Number(sessionStorage.getItem(KEY)) || 0, steps.length - 1);
  const panel = document.createElement('aside');
  panel.className = 'dp-tour';
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-modal', 'false');
  panel.setAttribute('aria-labelledby', 'dp-tour-title');
  const repo = /^https:\/\/github\.com\//.test(config.github_url || '') ? config.github_url : '';
  function close() {
    sessionStorage.removeItem(KEY);
    document.removeEventListener('keydown', onKey);
    panel.remove();
  }
  function onKey(event) {
    if (event.key === 'Escape') close();
  }
  async function show(next, run = true) {
    index = next;
    sessionStorage.setItem(KEY, String(index));
    const step = steps[index];
    panel.innerHTML = `<div class="dp-row"><span class="dp-label">Tour · ${index + 1} of ${steps.length}</span>
      <button type="button" class="dp-link" data-tour="close" aria-label="Close the tour">Close</button></div>
      <h2 id="dp-tour-title">${esc(step.title)}</h2><p>${esc(step.text)}</p>
      ${
        repo
          ? `<p class="dp-caption">Source · ${step.files
              .map(
                f =>
                  `<a href="${esc(repo)}/blob/main/${esc(f)}" target="_blank"
                    rel="noopener noreferrer">${esc(f.split('/').pop())}</a>`,
              )
              .join(' · ')}</p>`
          : ''
      }
      <div class="dp-row"><button type="button" class="button" data-tour="back" ${index ? '' : 'disabled'}>Back</button>
      ${
        index < steps.length - 1
          ? '<button type="button" class="button primary" data-tour="next">Next</button>'
          : '<a class="button primary" href="#status" data-tour="done">Open status</a>'
      }</div>`;
    $('[data-tour=next], [data-tour=done]', panel)?.focus();
    if (run) {
      const advance = panel.querySelector('[data-tour=next]');
      if (advance) advance.setAttribute('aria-disabled', 'true');
      try {
        await step.run();
      } finally {
        advance?.removeAttribute('aria-disabled');
      }
    }
  }
  panel.addEventListener('click', event => {
    const button = nearest(event, '[data-tour]');
    if (button?.getAttribute('aria-disabled') === 'true') return;
    const action = button?.dataset.tour;
    if (action === 'close' || action === 'done') close();
    if (action === 'back' && index > 0) show(index - 1);
    if (action === 'next' && index < steps.length - 1) show(index + 1);
  });
  document.addEventListener('keydown', onKey);
  document.body.append(panel);
  return show(index);
}
