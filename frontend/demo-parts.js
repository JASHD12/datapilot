/** What the live demos share: the live or recorded label, the source links and reaching a sleeping API. */
import {showConnection} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {waitForReady} from './live.js?v=0.10.0-5c61732c';
import {esc} from './ui.js?v=0.10.0-5c61732c';

const repo = 'https://github.com/JASHD12/datapilot/blob/main/';

/** @param {string} code @param {string} test @param {string} report Paths in the repository. */
export const proofLinks = (code, test, report) =>
  `<p class="dp-proof">${[
    ['Code', code],
    ['Test', test],
    ['Report', report],
  ]
    .map(
      ([name, path]) =>
        `<a href="${repo}${esc(path)}" target="_blank" rel="noopener noreferrer">${name} · ${esc(path.split('/').pop())}</a>`,
    )
    .join('')}</p>`;

/** Say whether a result comes from the API now or from the committed record. */
export function setSource(element, date) {
  element.className = 'dp-label' + (date ? ' dp-archive' : '');
  element.textContent = date ? `Recorded · ${date}` : 'Live';
}

/**
 * Prepare the API for a demo. A sleeping Space gets up to three minutes, and the visitor sees the progress.
 * @param {import('./types.d.ts').DemoContext} context
 * @param {HTMLElement} status
 */
export async function reachApi({base, signal, indicator}, status) {
  if (!base) {
    status.textContent = 'This copy of the site has no live API. The recorded result is shown.';
    return false;
  }
  status.textContent = 'Checking the live API…';
  const info = await readJSON(base + '/ready', {signal, timeout: 6000}).catch(() => null);
  let ready = info?.ready === true;
  if (!ready) {
    showConnection(indicator, 'API waking', true);
    ready = await waitForReady(base, {
      signal,
      onProgress: ({elapsed, limit}) => {
        if (!signal.aborted)
          status.textContent = `Waking the live API · ${Math.round(elapsed / 1000)} s of up to ${Math.round(
            limit / 1000,
          )} s. The recorded result stays below.`;
      },
    });
  }
  if (signal.aborted) return false;
  showConnection(indicator, ready ? 'API connected' : 'API unavailable', !ready);
  if (!ready) status.textContent = 'The live API did not answer. The recorded result stays below.';
  return ready;
}
