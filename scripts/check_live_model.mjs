/**
 * Does the deployed site have its language model, and does the model answer?
 *
 *   node scripts/check_live_model.mjs --site https://datapilot-analyst.pages.dev
 *
 * Without the Workers AI binding the site offers saved answers only; that is a valid state. With it, one question of
 * the recorded study goes to the model twice, so each run costs two calls of the free daily allowance.
 */
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {parseArgs} from 'node:util';
import {MODEL, PROMPT_VERSION, checkGeneration, normalizeContexts, pickContext} from '../frontend/generation-core.js';

const CASE = 'test-rating-groups';
const read = async name => JSON.parse(await readFile(new URL(`../frontend/${name}`, import.meta.url), 'utf8'));

/** Returns {state: 'saved-only' | 'unavailable' | 'live', answers}. Throws when an answer is not what the page expects. */
export async function checkLiveModel(site, fetcher = fetch) {
  const ask = async (path, body) => {
    const response = await fetcher(new URL(path, site), {
      method: body ? 'POST' : 'GET',
      // pages.dev may refuse default script agents (docs/SOURCES.md).
      headers: {'User-Agent': 'datapilot-deploy-verify', ...(body ? {'Content-Type': 'application/json'} : {})},
      body: body && JSON.stringify(body),
      signal: AbortSignal.timeout(60000),
    });
    return {status: response.status, data: await response.json()};
  };
  const health = await ask('/api/generation-health');
  if (health.status === 503 && health.data.error?.code === 'unconfigured') return {state: 'saved-only', answers: []};
  assert.equal(health.status, 200, 'The health route failed.');
  assert.equal(health.data.ready, true);
  assert.equal(health.data.model.id, MODEL);

  const [study, corpus] = await Promise.all([read('generation-study.json'), read('retrieval-study.json')]);
  const {question} = study.cases.find(item => item.id === CASE);
  const answers = [];
  for (const variant of ['plain', 'grounded']) {
    const {status, data} = await ask('/api/generate', {question, variant});
    // The Worker gives one code for a used-up allowance and for a provider that is down.
    if (status === 503 && data.error?.code === 'provider_unavailable') return {state: 'unavailable', answers};
    assert.equal(status, 200, `The ${variant} request failed with ${status}.`);
    const contexts = variant === 'plain' ? [] : normalizeContexts(pickContext(question, corpus).contexts);
    assert.equal(data.model.id, MODEL);
    assert.equal(data.prompt_version, PROMPT_VERSION);
    assert.deepEqual(data.contexts, contexts, 'The model received other evidence than the search selects here.');
    assert.deepEqual(data.checks, checkGeneration(data.raw_answer, contexts, {truncated: data.completion.truncated}));
    answers.push({variant, status: data.status, ms: Math.round(data.timings.generation_ms), text: data.raw_answer});
  }
  return {state: 'live', answers};
}

if (import.meta.url === pathToFileURL(process.argv[1] || '').href) {
  const {site} = parseArgs({options: {site: {type: 'string'}}}).values;
  if (!site) throw new Error('Use --site with the address of the site.');
  const {state, answers} = await checkLiveModel(site);
  for (const answer of answers) console.log(JSON.stringify(answer));
  if (state === 'live') console.log('Model connected. It answered both ways and its checks repeat here.');
  else if (state === 'saved-only') console.log('No model connected. The page offers saved answers only.');
  else console.log('::warning::Model connected, but it did not answer: the daily allowance is used up or the provider is down.');
}
