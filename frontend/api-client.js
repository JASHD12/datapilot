/** Requests to the local app and to the analyst API. */

/** Call the local app. */
export async function api(path, options = {}) {
  const response = await fetch(path, options);
  const type = response.headers.get('content-type') || '';
  if (!type.includes('application/json')) throw new Error('The Python API is unavailable at this address.');
  const payload = await response.json();
  if (!response.ok)
    throw new Error(
      typeof payload.detail === 'string'
        ? payload.detail
        : 'The request could not be completed. Check the input and try again.',
    );
  return payload;
}

export async function post(path, data = {}) {
  return api(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
}

export const outcome = {
  answered: 'Answered',
  refused: 'Refused',
  clarify: 'Needs clarification',
  unavailable: 'Unavailable',
};

// A local install must never forward questions to the public deployment.
/** @param {import('./types.d.ts').SiteConfig} config @param {{hostname: string, origin: string}} location */
export function analystOrigin(config, location) {
  if (['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) || location.hostname.endsWith('.hf.space'))
    return location.origin;
  if (!config.analyst_api_url) return null;
  try {
    const url = new URL(config.analyst_api_url, location.origin);
    if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash) return null;
    return url.href.replace(/\/+$/, '');
  } catch {
    return null;
  }
}

/**
 * Request JSON without credentials. Fails with a sentence the page can show.
 * @param {string} url
 * @param {import('./types.d.ts').RequestOptions} [options]
 * @returns {Promise<any>}
 */
export async function readJSON(url, {signal, timeout = 10000, body} = {}) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (signal?.aborted) cancel();
  signal?.addEventListener('abort', cancel, {once: true});
  const timer = setTimeout(cancel, timeout);
  try {
    const response = await fetch(url, {
      signal: controller.signal,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      ...(body && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}),
    });
    if (response.status === 429) throw new Error('The request limit was reached. Please try again later.');
    if (response.status === 422 || response.status === 400)
      throw new Error('Check the question and its length, then try again.');
    if ([503, 504].includes(response.status) && response.headers.get('content-type')?.includes('application/json')) {
      const problem = await response.json();
      if (problem?.status === 'unavailable' && validAnswer(problem)) return problem;
    }
    if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) {
      throw new Error('The analyst API is unavailable. It may be starting up.');
    }
    return await response.json();
  } catch (error) {
    if (controller.signal.aborted) throw new Error('The request timed out. The service may be asleep.');
    if (error instanceof TypeError || error instanceof SyntaxError)
      throw new Error('The analyst API could not be reached.');
    throw error;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

/** @param {any} data @returns {data is import('./types.d.ts').Answer} */
export function validAnswer(data) {
  return Boolean(
    data &&
    Object.hasOwn(outcome, data.status) &&
    typeof data.answer === 'string' &&
    ['facts', 'citations', 'tools'].every(
      key => Array.isArray(data[key]) && data[key].every(entry => entry && typeof entry === 'object'),
    ),
  );
}
