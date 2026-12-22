/** Wake handling and shareable links for the analyst. No dependencies, no storage beyond the URL. */

const LANGUAGES = new Set(['en', 'pt', 'de', 'hi']);
const LISTS = new Set(['promise', 'model', 'freight']);
const DEMOS = new Set(['break', 'tables', 'search', 'planner', 'connect', 'model']);
const ROLES = new Set(['ai', 'ml', 'data', 'software']);

/**
 * Poll `${base}/ready` until the service answers ready, with backoff from 2 s to 10 s.
 * Resolves true when ready, false after `limitMs` or when `signal` aborts.
 * @param {string} base
 * @param {{signal?: AbortSignal, onProgress?: (progress: {attempt: number, elapsed: number, limit: number}) => void,
 *   limitMs?: number, fetchImpl?: typeof fetch, sleep?: (ms: number) => Promise<unknown>, now?: () => number}} [options]
 */
export async function waitForReady(
  base,
  {
    signal,
    onProgress = () => {},
    limitMs = 180000,
    fetchImpl = fetch,
    sleep = ms => new Promise(resolve => setTimeout(resolve, ms)),
    now = () => Date.now(),
  } = {},
) {
  const started = now();
  let delay = 2000,
    attempt = 0;
  while (!signal?.aborted && now() - started < limitMs) {
    attempt += 1;
    onProgress({attempt, elapsed: now() - started, limit: limitMs});
    try {
      // Bound the request itself too. A sleeping host can leave the TCP connection open.
      const timeout = AbortSignal.timeout(Math.max(1, Math.min(10000, Math.ceil(limitMs - (now() - started)))));
      const response = await fetchImpl(base + '/ready', {
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        cache: 'no-store',
        signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      });
      if (response.ok && (response.headers.get('content-type') || '').includes('application/json')) {
        const body = await response.json();
        if (body?.ready === true) return true;
      }
    } catch {
      // A sleeping Space answers with a waiting page or not at all. Keep polling.
    }
    if (signal?.aborted) return false;
    await sleep(Math.min(delay, Math.max(0, limitMs - (now() - started))));
    delay = Math.min(10000, delay * 2);
  }
  return false;
}

/**
 * Read `#analyst?q=…&k=…&lists=…&lang=…&role=…&tour=1` and `#demos?demo=…&q=…&sql=…&show=…&family=…`.
 * Unknown or out-of-range values are dropped.
 * @param {string} hash
 */
export function parseShare(hash) {
  const index = hash.indexOf('?');
  const params = new URLSearchParams(index >= 0 ? hash.slice(index + 1) : '');
  /** @type {import('./types.d.ts').Share} */
  const result = {};
  const q = (params.get('q') || '').trim();
  if (q.length >= 2 && q.length <= 512) result.question = q;
  const k = params.get('k');
  if (k !== null && /^\d{1,3}$/.test(k) && Number(k) <= 400) result.capacity = Number(k);
  const lang = params.get('lang');
  if (LANGUAGES.has(lang)) result.language = lang;
  if (ROLES.has(params.get('role'))) result.role = params.get('role');
  const lists = (params.get('lists') || '').split('-');
  if (lists.length === 2 && lists[0] !== lists[1] && lists.every(list => LISTS.has(list))) result.lists = lists;
  if (DEMOS.has(params.get('demo'))) result.demo = params.get('demo');
  const sql = (params.get('sql') || '').trim();
  if (sql && sql.length <= 1500) result.sql = sql;
  if (/^(both|rules|model|neither)$/.test(params.get('show'))) result.show = params.get('show');
  if (/^[a-z_.+]{1,40}$/.test(params.get('family') || '')) result.family = params.get('family');
  if (params.get('tour') === '1') result.tour = true;
  return result;
}

/**
 * Build a link to the analyst, or to a live demo when one is named. Only the hash carries state, so it never
 * reaches a server log.
 * @param {{origin: string, pathname: string}} location
 * @param {import('./types.d.ts').Share} share
 */
export function shareLink(location, {question, capacity, language, lists, demo, sql, show, family}) {
  const params = new URLSearchParams();
  if (demo) params.set('demo', demo);
  if (question) params.set('q', question.slice(0, 512));
  if (sql) params.set('sql', sql.slice(0, 1500));
  if (show) params.set('show', show);
  if (family) params.set('family', family);
  if (Number.isInteger(capacity) && capacity >= 0 && capacity <= 400) params.set('k', String(capacity));
  if (lists) params.set('lists', lists.join('-'));
  if (language && language !== 'en' && LANGUAGES.has(language)) params.set('lang', language);
  return `${location.origin}${location.pathname}#${demo ? 'demos' : 'analyst'}?${params}`;
}
