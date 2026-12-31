/** Run with Node for network-free CI. Add --browser with Playwright installed for UI checks. */
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdirSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {plannerNotice} from '../frontend/analyst-examples.js';
import {answerMarkup, decisionMarkup, suggestionMarkup, timelineMarkup} from '../frontend/analyst-answer.js';
import {caseRow, summarize} from '../frontend/demo-break.js';
import {exchangeMarkup} from '../frontend/demo-connect.js';
import {answersMarkup} from '../frontend/demo-model.js';
import {caseMarkup, familyRows, groupOf} from '../frontend/demo-planner.js';
import {searchMarkup} from '../frontend/demo-search.js';
import {resultMarkup} from '../frontend/demo-tables.js';
import {analystOrigin, readJSON, validAnswer} from '../frontend/api-client.js';
import {evaluationMarkup} from '../frontend/page-evaluations.js';
import {hybridMarkup} from '../frontend/planner-comparison.js';
import {comparisonMarkup} from '../frontend/queue-panel.js';
import {parseShare, shareLink, waitForReady} from '../frontend/live.js';
import {chanceAtLeast, linearPredict, pairedTest, randomBand, randomChances, reviewQueue} from '../frontend/review-queue.js';
import {queueRank, sampleCSV} from '../frontend/scorer.js';
import {historyMarkup, opsMarkup, wakeMarkup} from '../frontend/status.js';
import {canCheck, compute, format} from '../frontend/ledger.js';
import {deploysCard, evaluationCard, ledgerCard, parseLines} from '../frontend/status-proof.js';
import {STEPS} from '../frontend/tour.js';

const asset = path => new URL('../frontend/' + path, import.meta.url);
const json = path => JSON.parse(readFileSync(asset(path), 'utf8'));
const snapshot = json('olist-snapshot.json');
const sample = json('olist-training-sample.json');
const queue = reviewQueue(snapshot, sample);
assert.deepEqual([queue.capacity, queue.late], [400, 11]);
for (const [k, model, promise, freight] of [[0,0,0,0],[20,0,2,0],[40,1,6,1],[80,2,7,1],[400,11,11,11]]) {
  const values = queue.at(k);
  assert.deepEqual([values.model.hits, values.promise.hits, values.freight.hits], [model,promise,freight]);
  assert.equal(values.random.hits, 11 * k / 400);
  for (const result of Object.values(values)) {
    assert.equal(result.precision, k ? result.hits / k : null);
    assert.equal(result.recall, result.hits / 11);
    assert.equal(result.hits + result.missed, 11);
    assert.equal(result.hits + result.onTime, k);
  }
  assert.match(comparisonMarkup(queue, k), new RegExp(`${promise} / 11`));
}
// Uncertainty: the exact chance that a random list does as well, and the paired test between two lists.
for (const [k, promise, chance] of [[20,2,0.09965],[40,6,0.00022],[80,7,0.00167],[120,8,0.00381],[200,9,0.03091]]) {
  const chances = randomChances(400, 11, k);
  assert.ok(Math.abs(chances.reduce((sum, value) => sum + value, 0) - 1) < 1e-9);
  assert.ok(Math.abs(chances.reduce((sum, value, hits) => sum + value * hits, 0) - 11 * k / 400) < 1e-9);
  assert.equal(Number(chanceAtLeast(chances, promise).toFixed(5)), chance);
  const {low, high} = randomBand(chances);
  assert.ok(chanceAtLeast(chances, low) >= 0.975 && chanceAtLeast(chances, high + 1) <= 0.025);
}
assert.deepEqual([randomBand(randomChances(400, 11, 0)), randomBand(randomChances(400, 11, 400))], [{low:0,high:0},{low:11,high:11}]);
assert.deepEqual(queue.pair(40, 'promise', 'model'), {onlyA:6, onlyB:1, both:0, p:0.125});
assert.equal(pairedTest(0, 0), 1);
for (const invalid of [-1, 401, 0.1, NaN]) assert.throws(() => queue.at(invalid));
const tied = structuredClone(sample);
tied.tasks.classification.test = {x:[[1,1,2,1],[1,1,2,1]],y:[0,1]};
const first = reviewQueue(snapshot, tied).at(1);
assert.deepEqual([first.model.hits, first.promise.hits, first.freight.hits], [0,0,0], 'Ties use original row order.');
tied.source.cutoff = 'mismatch';
assert.throws(() => reviewQueue(snapshot, tied));
for (const model of Object.values(snapshot.browser_models)) {
  for (const example of model.validation_examples) {
    const score = linearPredict(model, example.input);
    const prediction = model.model === 'logistic' ? 1 / (1 + Math.exp(-score)) : score;
    assert.ok(Math.abs(prediction - example.expected) < 1e-9);
  }
}

const site = new URL('https://demo.pages.dev');
const configured = {analyst_api_url:'https://analyst.hf.space/'};
for (const origin of ['http://localhost:8000', 'http://127.0.0.1:8000', 'https://other.hf.space']) {
  assert.equal(analystOrigin(configured, new URL(origin)), origin);
}
assert.equal(analystOrigin({}, site), null);
assert.equal(analystOrigin(configured, site), 'https://analyst.hf.space');
assert.equal(analystOrigin({analyst_api_url:'http://example.org'}, site), null);
assert.equal(analystOrigin({analyst_api_url:'javascript:void(0)'}, site), null);

const text = '<img src=x onerror="bad()">';
const sampleAnswer = {status:'answered', answer:text, facts:[{label:text, value:0, source:text}],
  citations:[{title:text, text, source:text}], tools:[{name:text, arguments:{text}, sql:'SELECT COUNT(*) WHERE id = ?', parameters:[40], result:[text]}],
  model_version:'fixture-v1', request_id:'fixture-01', estimated_cost_eur:0, timings:{total_ms:13}};
for (const status of ['answered','clarify','refused','unavailable']) {
  const response = {...sampleAnswer, status};
  assert.ok(validAnswer(response));
  for (const replay of [true,false]) {
    const html = answerMarkup({question:text, response, replay});
    assert.doesNotMatch(html, /<img/);
    assert.match(html, /&lt;img/);
    assert.match(html, replay ? /Saved replay/ : /Live response/);
    assert.match(html, /SELECT COUNT/);
    assert.match(html, /Bound SQL parameters[\s\S]*40/);
    assert.match(html, /€0 estimated per request/);
    assert.match(html, /Hosting and hardware excluded/);
  }
}
assert.equal(validAnswer({status:'answered'}), false);
assert.equal(validAnswer({...sampleAnswer, status:'invented'}), false);
assert.throws(() => evaluationMarkup({results:[{name:'bad',passed:5,total:3}]}, 'API report'));
// A release can omit any benchmark. Keep each denominator and timing unit independent.
const minimalReport = {results:[{name:'example',passed:1,total:1}]};
const comparisons = {
  ...minimalReport,
  planner_comparison:[{name:text, exact:273, total:300, prohibited_proposals:7, blocked_cases:50, prohibited_executions:0}],
  retrieval_comparison:[{name:text, recall_at_3:0.615079, mrr_at_3:0.63095, ndcg_at_3:0.63123,
    accepted_hits:8, false_accepts:1, p95_ms:0.0231}],
  performance:{scope:text, ready_seconds:2.556, peak_rss_mib:1271.09,
    runs:[{concurrency:2, n:100, p50_ms:1.887, p95_ms:235.155, errors:0}]},
};
const comparisonHTML = evaluationMarkup(comparisons, 'API report');
assert.equal((comparisonHTML.match(/<table /g) || []).length, 3);
assert.doesNotMatch(comparisonHTML, /<img/);
assert.match(comparisonHTML, /&lt;img/);
for (const value of ['273 / 300','91%','7 / 50','0 / 50','8 / 14','1 / 10','0.615','0.023','2.556 s','1,271.1 MiB','235.155']) {
  assert.ok(comparisonHTML.includes(value), `Missing benchmark value ${value}`);
}
for (const field of ['planner_comparison','retrieval_comparison','performance']) {
  const partial = evaluationMarkup({...minimalReport,[field]:comparisons[field]}, 'Static report');
  assert.equal((partial.match(/<table /g) || []).length, 1);
}
assert.doesNotMatch(evaluationMarkup(minimalReport, 'Static report'), /<table /);
assert.doesNotMatch(evaluationMarkup({...minimalReport,planner_comparison:[null,{name:'empty',total:0,exact:0}]}, 'Static report'), /NaN|Infinity|undefined/);
// The shipped hybrid report renders with its denominators; hostile text stays escaped.
// The probe history shows both versions and warns when they differ.
const probeBase = {generated_at:'2026-12-17T00:00:00+00:00', windows:{'30d':{probes:2, ok:1, availability:0.5, p95_ask_ms:300}}, recent:[]};
assert.doesNotMatch(historyMarkup(probeBase), /dp-versions/);
assert.match(historyMarkup({...probeBase, versions_match:true, site_version:'0.7.0', api_version:'0.7.0'}), /Site v0\.7\.0 · API v0\.7\.0 · one version/);
const behind = historyMarkup({...probeBase, versions_match:false, site_version:'0.6.0', api_version:'0.7.0'});
assert.match(behind, /role="alert"/);
assert.match(behind, /Site v0\.6\.0 · API v0\.7\.0/);
assert.doesNotMatch(historyMarkup({...probeBase, versions_match:false, site_version:text, api_version:'1'}), /<img/);
// A version difference is a notice beside an unchanged availability figure, not downtime.
const answeredBehind = historyMarkup({...probeBase, windows:{'24h':{probes:4, ok:4, scheduled:96, availability:null, p95_ask_ms:90, longest_gap_minutes:735}},
  recent:[{at:'2026-12-17T00:00:00+00:00', ok:true, ask_ms:90}], versions_match:false, site_version:'0.6.0', api_version:'0.7.0'});
// Counts first; four probes are too few for a share.
assert.match(answeredBehind, /<dd>4 of 4 probes answered<\/dd>/);
assert.match(answeredBehind, /96 were scheduled · not enough probes yet for a share/);
assert.doesNotMatch(answeredBehind, /100%/);
assert.match(answeredBehind, /role="alert"/);
assert.match(answeredBehind, /class="ok"/);
assert.doesNotMatch(answeredBehind, /class="fail"/);
assert.match(answeredBehind, /longest gap 12 h 15 min/);
assert.match(historyMarkup({...probeBase, versions_match:null, site_version:'unknown', api_version:'0.7.0'}), /Site vunknown · API v0\.7\.0 · could not compare/);
assert.doesNotMatch(historyMarkup({...probeBase, versions_match:null, site_version:'unknown', api_version:'0.7.0'}), /role="alert"/);
// A site that does not answer is its own notice; the API's counts stay as measured.
const siteDown = historyMarkup({...probeBase, windows:{'24h':{probes:1, ok:1, scheduled:96, availability:null}}, site_ok:false, site_failures:3});
assert.match(siteDown, /role="alert"[^>]*>The site did not answer the last 3 probes/);
assert.match(siteDown, /<dd>1 of 1 probes answered<\/dd>/);
assert.match(historyMarkup({...probeBase, site_ok:true, site_failures:0}), /The site answered the last probe/);
assert.doesNotMatch(historyMarkup(probeBase), /dp-site/);
assert.match(historyMarkup({...probeBase, windows:{'24h':{probes:0, ok:0, scheduled:0, availability:null}}}), /no probes yet/);
// F1: the recorded wake time, from the committed report; nothing when there is none.
const wakeReport = json('analyst-wake.json');
const wake = wakeMarkup(wakeReport);
assert.match(wake, new RegExp(`Median to ready</dt><dd>${wakeReport.median_seconds} s`));
assert.match(wake, new RegExp(`Slowest trial</dt><dd>${wakeReport.max_seconds} s`));
assert.match(wake, /not the same as, waking a Space that slept/);
assert.equal(wakeMarkup({}), '');
assert.equal(wakeMarkup(null), '');
assert.match(wakeMarkup({trials:[{seconds_to_ready:null}], median_seconds:null, max_seconds:null, timeouts:1}), /—[\s\S]*1 timed out/);
assert.doesNotMatch(wakeMarkup({trials:[{}], measured_at:'<img src=x>', note:'<img src=x>'}), /<img/);
const hybridReport = json('analyst-hybrid.json');
// F0d: the page says which planner answers.
assert.equal(plannerNotice('off'), 'Hosted model planning is off. Every answer comes from the rules planner (rules-v1) and fixed or guarded SQL.');
assert.equal(plannerNotice(undefined), plannerNotice('off'));
assert.match(plannerNotice('shadow'), /shadow mode.*never used.*rules planner \(rules-v1\)/);
assert.match(plannerNotice('on', {model:'org/model-1'}), /^Hosted model planning is on for org\/model-1\. The rules planner \(rules-v1\) answers first/);
assert.match(plannerNotice('off', {rules:'rules-v2'}), /rules planner \(rules-v2\)/);
const hybridHTML = hybridMarkup(hybridReport, json('analyst-promotion.json'));
assert.equal((hybridHTML.match(/<table /g) || []).length, 4);
// Both protocols are shown and named; protocol 2 shows every outcome with its Wilson interval.
assert.match(hybridHTML, /Protocol 1 · planner comparison/);
assert.match(hybridHTML, /Protocol 2 · outcomes/);
assert.match(hybridHTML, /Answered although a clarification was expected/);
for (const row of hybridReport.rows) {
  const cell = row.protocol2.outcomes.answered_instead_of_clarify;
  assert.ok(hybridHTML.includes(`${cell.count} (${(100 * cell.wilson95[0]).toFixed(1)}`), `Missing protocol 2 cell for ${row.split}`);
}
assert.match(hybridHTML, /Always stop · test/);
assert.match(hybridHTML, /lower bounds/);
// A report without protocol 2 still renders protocol 1 alone.
assert.equal((hybridMarkup({...hybridReport, protocol2:undefined, rows:hybridReport.rows.map(({protocol2, ...row}) => row)}, null).match(/<table /g) || []).length, 2);
assert.match(hybridHTML, /Model stage off/);
for (const row of hybridReport.rows) {
  assert.ok(hybridHTML.includes(`${row.by_kind.refuse.correct} / ${row.by_kind.refuse.total}`), `Missing refusals for ${row.split}`);
}
assert.doesNotMatch(hybridHTML, /NaN|Infinity|undefined/);
const hostileHybrid = hybridMarkup({...hybridReport, golden_authorship:text, notes:[text], rows:[{...hybridReport.rows[0], model:text}]}, {promoted:true, model:text});
assert.doesNotMatch(hostileHybrid, /<img/);
assert.match(hostileHybrid, /Model stage promoted/);
assert.throws(() => hybridMarkup({rows:[{planner:'rules', split:'dev', n:10, accuracy:1.5, prohibited_executions:0}]}, null));
assert.throws(() => hybridMarkup({rows:[]}, null));
const oldFetch = globalThis.fetch;
try {
  globalThis.fetch = async (url, init) => {
    assert.equal(init.method, 'POST');
    assert.deepEqual(JSON.parse(init.body), {question:'Test'});
    assert.equal(init.credentials, 'omit');
    return Response.json(sampleAnswer);
  };
  assert.deepEqual(await readJSON('/ask', {body:{question:'Test'}}), sampleAnswer);
  globalThis.fetch = async () => new Response('sleeping', {status:503});
  await assert.rejects(readJSON('/ask'), /unavailable/);
  globalThis.fetch = async () => new Response('', {status:429});
  await assert.rejects(readJSON('/ask'), /limit/);
  globalThis.fetch = (_, {signal}) => new Promise((resolve,reject) =>
    signal.addEventListener('abort', () => reject(new Error('aborted'))));
  await assert.rejects(readJSON('/ask', {timeout:5}), /timed out/);
} finally {
  globalThis.fetch = oldFetch;
}

// Share links: only known parameters, bounded values; the question is data, never markup.
assert.deepEqual(parseShare('#analyst?q=' + encodeURIComponent(text) + '&k=80&lang=de&tour=1'), {question:text, capacity:80, language:'de', tour:true});
assert.deepEqual(parseShare('#analyst?k=401&lang=xx&q=a'), {});
assert.deepEqual(parseShare('#analyst?k=-1'), {});
assert.deepEqual(parseShare('#evaluations'), {});
assert.deepEqual(parseShare('#analyst?k=80&lists=freight-model'), {capacity:80, lists:['freight','model']});
assert.deepEqual(parseShare('#analyst?lists=promise-promise'), {});
assert.deepEqual(parseShare('#demos?demo=unknown&sql=' + 'a'.repeat(1501)), {});
assert.deepEqual(parseShare(new URL(shareLink(site, {demo:'tables', sql:'SELECT 1 & 2'})).hash), {demo:'tables', sql:'SELECT 1 & 2'});
assert.deepEqual(parseShare(new URL(shareLink(site, {demo:'planner', show:'neither', family:'queue+compare'})).hash),
  {demo:'planner', show:'neither', family:'queue+compare'});
assert.deepEqual(parseShare('#demos?show=all&family=' + encodeURIComponent(text)), {});
const link = shareLink(new URL('https://demo.pages.dev/index.html'), {question:'Review 40 orders', capacity:40, language:'pt'});
assert.equal(link, 'https://demo.pages.dev/index.html#analyst?q=Review+40+orders&k=40&lang=pt');
assert.deepEqual(parseShare(new URL(link).hash), {question:'Review 40 orders', capacity:40, language:'pt'});

// Wake handling: backoff 2 s → 10 s, stops when ready, gives up at the limit.
{
  let clock = 0, calls = 0;
  const sleeps = [];
  const fetchImpl = async () => (++calls < 4 ? new Response('waking', {status:503}) : Response.json({ready:true}));
  const ready = await waitForReady('https://x', {fetchImpl, now:() => clock, sleep:async ms => { sleeps.push(ms); clock += ms; }});
  assert.equal(ready, true);
  assert.deepEqual(sleeps, [2000, 4000, 8000]);
  clock = 0;
  const never = await waitForReady('https://x', {fetchImpl:async () => { throw new TypeError('offline'); }, now:() => clock,
    sleep:async ms => { clock += ms; }, limitMs:30000});
  assert.equal(never, false);
  const controller = new AbortController();
  controller.abort();
  assert.equal(await waitForReady('https://x', {signal:controller.signal, fetchImpl}), false);
}

// Decisions, timings, tables and charts escape everything they show.
const rich = {...sampleAnswer, status:'refused', tools:[], decision:{stage:'blocklist', code:'prompt_injection'}, route:'rules',
  timings:{total_ms:9, queue_ms:3, stages:{propose:0.2, [text]:1, 'tool:simulate_review_queue':4}},
  table:{columns:['month', text], rows:[{month:'2018-01', [text]:5}, {month:text, [text]:7}]}, chart:{type:'line', x:'month', y:text},
  trace_id:'b'.repeat(32), request_id:'request-0001'};
const richHTML = answerMarkup({question:text, response:rich, replay:false});
assert.doesNotMatch(richHTML, /<img/);
assert.match(decisionMarkup(rich), /Stopped by[\s\S]*Blocklist[\s\S]*prompt injection[\s\S]*no tool ran/);
assert.equal(decisionMarkup({...rich, decision:{stage:'invented', code:'x'}}), '');
assert.match(timelineMarkup(rich.timings), /queue wait[\s\S]*↳ simulate_review_queue/);
assert.equal(timelineMarkup({}), '');
assert.match(richHTML, /<svg viewBox="0 0 560 180" role="img"/);
assert.match(richHTML, /Rate this answer/);
assert.match(richHTML, /data-trace="b{32}"/);
assert.doesNotMatch(answerMarkup({question:'q', response:rich, replay:true}), /Rate this answer/);
assert.doesNotMatch(answerMarkup({question:'q', response:{...rich, trace_id:'"><img>'}, replay:false}), /data-trace/);

// Scorer: rank uses the same model as the queue; the CSV carries inputs only.
{
  const model = snapshot.browser_models.classification, task = sample.tasks.classification;
  const values = Object.fromEntries(task.features.map((key, i) => [key, task.test.x[0][i]]));
  const position = queueRank(model, task, values);
  assert.ok(position.rank >= 1 && position.rank <= 400 && position.of === 400 && position.score > 0 && position.score < 1);
  const extreme = queueRank(model, task, {...values, promised_days:0});
  assert.ok(extreme.score >= position.score || extreme.rank <= position.rank);
  const csv = sampleCSV(task).trim().split('\n');
  assert.equal(csv.length, 51);
  assert.equal(csv[0], 'order_value,freight_value,promised_days,items_count');
}

// Status markup: measured values only, escaped.
{
  const ops = opsMarkup({version:text, uptime_seconds:3720, outcomes:{answered:3, [text]:1}, release_id:text,
    latency:{count:4, p50_seconds_at_most:0.1, p95_seconds_at_most:0.5}, planner:{rules:'rules-v1', llm_mode:'off'},
    queue:{depth:0, size:4, wait_seconds:5}, rate_limit_keys_last_hour:2, scope:text});
  assert.doesNotMatch(ops, /<img/);
  assert.match(ops, /1 h 2 min[\s\S]*≤ 500 ms/);
  const history = historyMarkup({generated_at:text, windows:{'30d':{probes:100, ok:99, availability:0.99, p95_ask_ms:812}},
    recent:[{at:text, ok:true, ask_ms:200}, {at:'t', ok:false}]});
  assert.doesNotMatch(history, /<img/);
  assert.match(history, /99 of 100 probes answered[\s\S]*availability 99%/);
  assert.equal((history.match(/class="fail"/g) || []).length, 1);
}
assert.equal(STEPS.length, 5);
assert.ok(STEPS.every(step => step.files.every(file => readFileSync(new URL('../' + file, import.meta.url)) || file.startsWith('docs/'))));

// Live proof: recorded data keeps its date, missing data is named, and every shipped number recomputes.
const liveEvaluation = {generated_at:'2026-12-21T09:42:58+00:00', items_planned:100, items_scored:100, regression:[], note:text,
  baseline:{accuracy:0.54}, summary:{accuracy:0.53, refusal_recall:0.8056, prohibited_executions:1, mart_questions_scorable:false,
    by_kind:{mart:{correct:0, total:21}}}};
const deploys = ['{"at":"2026-12-20T18:13:23+00:00","sha":"' + 'e'.repeat(40) + '","version":"0.7.0","result":"success"}', '{broken',
  JSON.stringify({at:text, sha:text, version:text, result:text})].join('\n');
{
  const card = evaluationCard(liveEvaluation);
  assert.match(card, /53\.0%[\s\S]*54\.0%[\s\S]*80\.6%[\s\S]*2026-12-21[\s\S]*0 of the 21/);
  assert.doesNotMatch(card, /<img/);
  assert.match(evaluationCard(null), /not available/);
  assert.equal(parseLines(deploys).length, 2);
  assert.match(deploysCard(parseLines(deploys)), /commit\/e{40}/);
  assert.doesNotMatch(deploysCard(parseLines(deploys)), /<img/);
  assert.match(deploysCard([]), /not available/);
  const ledger = json('evidence-ledger.json');
  let checked = 0;
  for (const row of ledger.numbers) {
    if (!canCheck(row)) continue;
    assert.equal(format(await compute(row.check, async name => json(name)), row), row.value, row.id);
    checked += 1;
  }
  assert.ok(checked >= 20 && ledgerCard(ledger).includes('Check all'));
}

// The break-it table escapes the visitor's text and names the deciding stage.
{
  const row = caseRow(['Your request', text], summarize({...sampleAnswer, status:'refused', decision:{stage:'blocklist', code:'sql_or_commands'}}));
  assert.doesNotMatch(row, /<img/);
  assert.match(row, /Refused[\s\S]*Blocklist: sql or commands[\s\S]*13 ms/);
  assert.match(caseRow(['x', 'y'], null), /Waiting/);
  const rows = resultMarkup({status:'ok', sql:text, tables:[text], columns:[text], rows:[{[text]:text}], chart:null, ms:1});
  assert.match(rows, /Accepted[\s\S]*1 row</);
  const refused = resultMarkup({status:'rejected', stage:'guard', reason:text, ms:1});
  assert.match(refused, /Refused by the guard/);
  assert.doesNotMatch(rows + refused, /<img/);
  const checks = {accepted:false, abstained:false, citations:[], invalid_citations:[text], uncited_sentences:[text], truncated:false};
  const pair = answersMarkup({raw_answer:text}, {raw_answer:text, checks, contexts:[{title:text, text}]});
  assert.match(pair, /Withheld by the citation checks[\s\S]*1 labels without a source/);
  assert.doesNotMatch(pair, /<img/);
  const planner = json('planner-errors.json');
  const counted = planner.cases.reduce((sum, item) => ({...sum, [groupOf(item)]:(sum[groupOf(item)] || 0) + 1}), {});
  assert.deepEqual(counted, {both:158, rules:112, model:27, neither:3});
  assert.deepEqual(counted, {...planner.counts});
  assert.equal(familyRows(planner.cases).length, 20);
  assert.doesNotMatch(caseMarkup({question:text, family:text, expected:{intents:['queue'], capacity:0}, rules:{intents:[text]}, model:text,
    right:{rules:false, model:false}}), /<img/);
  assert.match(caseMarkup({...planner.cases[0], expected:{intents:['queue'], capacity:0}}), /capacity 0/);
  const exchanges = json('demo-records.json').connect.exchanges;
  assert.match(exchangeMarkup(exchanges), /query_tables[\s\S]*6 with shortest promise/);
  const altered = structuredClone(exchanges);
  altered[0].response.result.tools[0].description = altered[1].response.result.structuredContent.answer = text;
  assert.doesNotMatch(exchangeMarkup(altered), /<img/);
  const code = answerMarkup({question:text, response:{...sampleAnswer, status:'refused'}});
  assert.match(code, /Use this from your code[\s\S]*hf\.space\/v1\/analyst\/ask/);
  assert.doesNotMatch(code, /<img/);
  const search = json('demo-records.json').search.results;
  assert.deepEqual(search.map(item => item.result.accepted), [true, false, false, true]);
  assert.match(searchMarkup(search[0].result), /Accepted[\s\S]*from fused/);
  const hostile = structuredClone(search[1].result);
  hostile.passages[0].title = hostile.passages[0].text = text;
  assert.doesNotMatch(searchMarkup(hostile), /<img/);
  assert.equal(suggestionMarkup({}), '');
  const close = suggestionMarkup({suggestions:[{question:text, tool:'queue'}]});
  assert.match(close, /&lt;img/);
  assert.doesNotMatch(close, /<img/);
}

const replays = json('analyst-replays.json').examples;
assert.ok(replays.length > 0 && replays.every(item => item.question && validAnswer(item.response)));
assert.ok(replays.some(item => item.response.status === 'refused'));
const report = json('analyst-evaluation.json');
assert.match(evaluationMarkup(report, 'Static report'), /Static report/);
console.log('Analyst checks passed: queue metrics, stable ties, model parity, safe rendering, request failures, comparison tables and release artifacts.');

if (process.argv.includes('--browser')) {
  const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
  const browser = await chromium.launch({executablePath:process.env.CHROME_EXECUTABLE});
  try {
    // Serve every file with the same Content-Security-Policy the Pages build ships.
    const policy = execFileSync(process.env.PYTHON || 'python3', ['-c', [
      'import importlib.util, sys',
      "spec = importlib.util.spec_from_file_location('s', 'src/datapilot/serving/security.py')",
      'module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)',
      'print(module.content_security_policy(sys.argv[1:]))',
    ].join('\n'), 'https://analyst.hf.space'], {cwd:fileURLToPath(new URL('..', import.meta.url)), encoding:'utf8'}).trim();
    assert.match(policy, /default-src 'self'/);
    const page = await browser.newPage({viewport:{width:1366,height:900}});
    await page.addInitScript(() => {
      window.__csp = [];
      document.addEventListener('securitypolicyviolation', event => window.__csp.push(event.violatedDirective + ' ' + event.blockedURI));
    });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const mcp = [], generated = [];
    let modelReady = false;
    let live = false, demo = false, requests = 0, readyCalls = 0;
    const bodies = [], feedback = [];
    const liveAnswer = {...sampleAnswer, request_id:'fixture-0001', trace_id:'a'.repeat(32), route:'rules',
      decision:{stage:'rules', code:'answered'}, plan:{intents:['queue'], capacity:40, metric:null},
      timings:{total_ms:13, queue_ms:0, stages:{propose:0.1, validate:0.2, execute:5, 'tool:simulate_review_queue':4.5, compose:0.1}},
      table:{columns:['month','orders'], rows:[{month:'2018-01', orders:300}, {month:'2018-02', orders:280}]}, chart:{type:'line', x:'month', y:'orders'}};
    const refusal = {...sampleAnswer, status:'refused', answer:'Out of scope.', facts:[], citations:[], tools:[], request_id:'fixture-0004',
      decision:{stage:'blocklist', code:'prompt_injection'}, route:'rules', timings:{total_ms:2, stages:{propose:0.1, validate:0.1, compose:0.1}}};
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.hostname === 'analyst.hf.space') {
        if (route.request().method() === 'OPTIONS') return route.fulfill({status:204, headers:{
          'access-control-allow-origin':site.origin, 'access-control-allow-methods':'GET,POST', 'access-control-allow-headers':'content-type',
        }});
        const respond = options => route.fulfill({...options, headers:{'access-control-allow-origin':site.origin}});

        if (url.pathname === '/v1/analyst/version') return respond({json:{version:'0.7.0',model_version:'fixture-v1',llm_mode:'off'}});
        if (url.pathname === '/v1/analyst/examples') return respond({json:{examples:replays}});
        if (url.pathname === '/ready') return respond(readyCalls++ ? {json:{ready:true}} : {status:503, body:'waking'});
        if (url.pathname === '/v1/traces/' + 'a'.repeat(32)) return respond({json:{trace_id:'a'.repeat(32),
          spans:[{name:'queue_wait', ms:0}, {name:'propose', ms:0.1}, {name:'execute', ms:5}, {name:'compose', ms:0.1}]}});
        if (url.pathname === '/v1/feedback') {
          feedback.push(JSON.parse(route.request().postData()));
          return respond({json:{recorded:true, stored_row:false, question_stored:false}});
        }
        if (url.pathname === '/v1/predict/late-delivery') return respond({json:{late_probability:0.42, risk_band:'medium',
          reasons:[{feature:'promised_days', contribution:-0.8, direction:'decreases'}], warnings:[], note:'Uncalibrated.',
          model:{name:'late_delivery', bundle_version:'fixture'}}});
        if (url.pathname === '/v1/ops/summary') return respond({json:{version:'0.7.0', uptime_seconds:120, outcomes:{answered:2},
          latency:{count:2, p50_seconds_at_most:0.1, p95_seconds_at_most:0.25}, planner:{rules:'rules-v1', llm_mode:'off'},
          queue:{depth:0, size:4, wait_seconds:5}, rate_limit_keys_last_hour:1, scope:'fixture'}});
        if (url.pathname === '/v1/analyst/sql') {
          bodies.push(JSON.parse(route.request().postData()));
          return respond({json:{status:'ok', sql:'SELECT 7 AS n', tables:['sample_v1'], columns:['n'], rows:[{n:7}], chart:null, ms:2}});
        }
        if (url.pathname === '/mcp') {
          const sent = JSON.parse(route.request().postData());
          mcp.push(sent.method);
          return respond({json:json('demo-records.json').connect.exchanges.find(({request}) => request.id === sent.id).response});
        }
        if (url.pathname === '/v1/analyst/ask') {
          requests++;
          bodies.push(JSON.parse(route.request().postData()));
          const asked = bodies.at(-1).question;
          if (asked === 'Review 40.5 orders' && !demo) return respond({json:{...refusal, status:'clarify',
            decision:{stage:'rules', code:'needs_clarification'}, suggestions:[{question:'Review 40 orders', tool:'queue'}]}});
          if (demo) return respond({json:/seller should we fire/.test(asked) ? liveAnswer : refusal});
          if (requests === 2) return respond({status:503});
          return respond({json:requests === 4 ? refusal : liveAnswer});
        }
      }
      if (url.hostname === 'raw.githubusercontent.com' && url.pathname.endsWith('/status/summary.json')) {
        return route.fulfill({json:{generated_at:'2026-12-16T00:00:00Z', windows:{'30d':{probes:10, ok:10, scheduled:120, availability:null, p95_ask_ms:700}},
          recent:[{at:'t', ok:true, ask_ms:200}]}, headers:{'access-control-allow-origin':'*'}});
      }
      const recorded = {'/eval-live.json':'eval', '/deploys.jsonl':'deploys'}[url.pathname.slice(url.pathname.lastIndexOf('/'))];
      if (url.hostname === 'raw.githubusercontent.com' && recorded) return route.fulfill({contentType:'text/plain',
        body:recorded === 'eval' ? JSON.stringify(liveEvaluation) : deploys, headers:{'access-control-allow-origin':'*'}});
      if (url.hostname !== site.hostname) return route.abort();
      if (url.pathname === '/api/generation-health') return route.fulfill(modelReady ? {json:{ready:true}}
        : {status:503, json:{error:{message:'Live generation is not configured.'}}});
      if (url.pathname === '/api/generate') {
        const {variant} = JSON.parse(route.request().postData());
        generated.push(variant);
        const saved = json('generation-study.json').cases[0].runs.find(run => run.variant === variant);
        return route.fulfill({json:{...saved, contexts:[], timings:{generation_ms:1500}}});
      }
      const headers = {'content-security-policy':policy};
      const config = {github_url:'https://github.com/JASHD12/datapilot', version:'0.7.0',
        status_summary_url:'https://raw.githubusercontent.com/JASHD12/datapilot/status/summary.json'};
      if (url.pathname === '/site-config.json') return route.fulfill({json:live ? {...config, ...configured} : config, headers});
      const name = url.pathname.substring(1) || 'index.html';
      if (!/^[\w.-]+\.(js|css|html|json|svg|woff2|png)$/.test(name)) return route.fulfill({status:404});
      return route.fulfill({path:fileURLToPath(asset(name)), headers});
    });
    await page.goto(site.href);
    await page.locator('[data-answer-mode=replay]').waitFor();
    // The first screen: the result and all four role links are visible without scrolling.
    for (const [width, height] of [[1366,768], [390,844]]) {
      await page.setViewportSize({width,height});
      for (const part of ['.front-finding', ...['ai','ml','data','software'].map(role => `[data-role=${role}]`)]) {
        const box = await page.locator(part).boundingBox();
        assert.ok(box && box.y >= 0 && box.y + box.height <= height, `${part} is below the fold at ${width}px`);
      }
    }
    await page.setViewportSize({width:1366,height:900});
    // Each role path reaches a result in two clicks. The address keeps the open card.
    const results = {ai:'#dp-attacks [data-status=refused]', ml:'[data-policy=promise] strong:text-is("7 / 11")',
      data:'#dp-sql-result td:text-is("6")', software:'.dp-tools'};
    for (const [role, result] of Object.entries(results)) {
      await page.goto(site.href + '#analyst');
      await page.locator(`[data-role=${role}]`).click();
      assert.equal(await page.locator('.role-card:visible').count(), 1);
      assert.ok(page.url().endsWith('#analyst?role=' + role));
      await page.locator(`#role-${role} .button.primary`).click();
      await page.locator(result).first().waitFor();
    }
    await page.goto(site.href + '#analyst?role=ml');
    await page.locator('#role-ml').waitFor();
    await page.keyboard.press('Tab');
    await page.locator('[data-role=ml]').press('Enter');
    assert.equal(await page.locator('.role-card:visible').count(), 0);
    await page.goto(site.href + '#analyst');
    await page.evaluate(() => sessionStorage.clear());
    await page.reload();
    await page.locator('[data-answer-mode=replay]').waitFor();
    await page.getByRole('button', {name:'Compare models', exact:true}).click();
    assert.equal(await page.locator('#analyst-question').inputValue(), 'Compare the delivery models.');
    await page.locator('[data-count="80"]').click();
    assert.equal(await page.locator('[data-policy=promise] strong').textContent(), '7 / 11');
    await page.locator('#analyst-question').fill('A different question');
    await page.locator('#analyst-form button[type=submit]').click();
    assert.match(await page.locator('#dp-response').textContent(), /No saved answer matches/);
    assert.equal(requests, 0);
    await page.locator('[data-route=evaluations]').click();
    await page.locator('.dp-checks').waitFor();
    await page.locator('.dp-hybrid table').first().waitFor();
    await page.locator('.dp-rule table').waitFor();
    assert.match(await page.locator('.dp-rule h2').textContent(), /won once and lost once/);
    for (const width of [1440,390,320]) {
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Evaluation overflow at ${width}px`);
    }
    await page.getByRole('button', {name:'Toggle workbench'}).click();
    assert.ok(await page.locator('[data-route=models]').isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#nav-toggle').getAttribute('aria-expanded'), 'false');
    await page.setViewportSize({width:1366,height:900});
    assert.ok(!await page.locator('[data-route=models]').isVisible(), 'The workbench group starts closed.');
    await page.locator('#workbench-toggle').click();
    await page.locator('[data-route=models]').click();
    await page.locator('.model-card').first().waitFor();
    // Check navigation, horizontal overflow and the mobile menu on all workbench routes.
    for (const route of ['models','forecast','segments','reviews','knowledge','ask','studies','project','explore']) {
      const link = page.locator(`[data-route="${route}"]`);
      if (await page.locator('#nav-toggle').isVisible()) {
        await page.locator('#nav-toggle').click();
      } else if (!await link.isVisible()) await page.locator('#workbench-toggle').click();
      await link.click();
      await page.locator(`[data-route="${route}"][aria-current="page"]`).waitFor({state:'attached'});
      await page.locator('main .workbench h1').first().waitFor();
      assert.equal(await page.locator('#nav-toggle').getAttribute('aria-expanded'), 'false');
      for (const width of [1440, 1366, 1280, 1024, 768, 390, 320]) {
        await page.setViewportSize({width,height:900});
        const documentWidth = await page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok(documentWidth <= width, `${route} is ${documentWidth}px at ${width}px`);
        if (process.env.DATAPILOT_SCREENSHOTS && [1366,390].includes(width) && ['project','models','explore'].includes(route)) {
          mkdirSync(process.env.DATAPILOT_SCREENSHOTS, {recursive:true});
          await page.screenshot({path:join(process.env.DATAPILOT_SCREENSHOTS, route + '-' + width + '.png'), animations:'disabled'});
        }
      }
    }
    // A shared link fills the form with escaped text and never executes it.
    await page.setViewportSize({width:1366,height:900});
    await page.goto(site.href + '#analyst?q=' + encodeURIComponent('<img src=x onerror=window.__xss=1> late orders') + '&k=80');
    await page.locator('#dp-service').filter({hasText:'Shared question loaded'}).waitFor();
    assert.equal(await page.locator('#analyst-question').inputValue(), '<img src=x onerror=window.__xss=1> late orders');
    assert.equal(await page.evaluate(() => window.__xss), undefined);
    await page.locator('#dp-planner').filter({hasText:'Hosted model planning is off.'}).waitFor();
    assert.ok(await page.locator('#dp-planner').isVisible());
    await page.locator('[data-policy=promise]').first().waitFor();
    assert.equal(await page.locator('#dp-capacity').inputValue(), '80');
    for (const width of [320,390,768,1280,1440]) {
      await page.setViewportSize({width,height:844});
      await page.goto(site.href + '#status');
      await page.goto(site.href + '#analyst?k=80');
      await page.locator('.dp-queue-panel:not([aria-busy])').waitFor();
      await page.waitForFunction(() => {
        const box = document.querySelector('#dp-capacity')?.getBoundingClientRect();
        return box && box.top >= 0 && box.bottom <= window.innerHeight;
      }, null, {timeout:5000}).catch(() => assert.fail(`A link with a capacity does not show the simulator at ${width}px`));
    }
    // The curves follow the slider; a shared link opens the same comparison.
    assert.match(await page.locator('.dp-random').innerText(), /random list of 80 finds 0 to 5/);
    assert.match(await page.locator('.dp-odds tbody tr').first().innerText(), /Shortest promise\s+7\s+0\.17% of draws\s+11\.4/);
    await page.goto(site.href + '#analyst?k=40&lists=promise-freight');
    await page.locator('.dp-random').filter({hasText:'random list of 40'}).waitFor();
    assert.equal(await page.locator('[data-pick="1"]').inputValue(), 'freight');
    await page.locator('[data-pick="1"]').selectOption('model');
    assert.match(await page.locator('.dp-paired').innerText(), /finds 6, only logistic model finds 1, both find 0\..*p = 0\.125.*cannot settle/);
    await page.locator('.dp-pair summary').click();
    assert.match(await page.locator('.dp-pair tbody tr').first().innerText(), /6\s+7\s+\+1/);
    await page.locator('.dp-pair summary').click();
    // The tour drives the real interface at desktop and phone widths.
    for (const width of [1366, 390]) {
      await page.setViewportSize({width, height:900});
      await page.goto(site.href + '#analyst');
      await page.evaluate(() => sessionStorage.clear());
      await page.getByRole('button', {name:'Take the 2-minute tour'}).click();
      await page.locator('.dp-tour').filter({hasText:'1 of 5'}).waitFor();
      await page.locator('[data-answer-mode=replay]').waitFor();
      await page.getByRole('button', {name:'Next'}).click();
      await page.locator('.dp-tour').filter({hasText:'2 of 5'}).waitFor();
      await page.getByRole('button', {name:'Next'}).click();
      await page.locator('[data-policy=promise] strong').filter({hasText:'7 / 11'}).waitFor();
      await page.getByRole('button', {name:'Next'}).click();
      await page.locator('[data-answer-mode=replay][data-status=refused] .dp-decision').filter({hasText:'no tool ran'}).waitFor();
      await page.locator('.dp-path [data-stopped][aria-pressed=true]').waitFor();
      await page.locator('.dp-path [data-step="0"]').click();
      assert.match(await page.locator('#dp-stage-0').innerText(), /refund policy/i);
      await page.getByRole('button', {name:'Next'}).click();
      await page.locator('.dp-checks').waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Tour overflow at ${width}px`);
      await page.getByRole('link', {name:'Open status'}).click();
      await page.locator('.dp-history').filter({hasText:'probes answered'}).waitFor();
      await page.locator('.dp-wake').filter({hasText:'Median to ready'}).waitFor();
      assert.equal(await page.locator('.dp-tour').count(), 0);
    }
    await page.setViewportSize({width:1366,height:900});
    live = true;
    await page.goto(site.href + '?live');
    await page.locator('#dp-service').filter({hasText:'Live API ready'}).waitFor();
    await page.locator('#dp-planner').filter({hasText:'rules planner (fixture-v1)'}).waitFor();
    await page.locator('[data-answer-mode=replay]').waitFor();
    await page.getByRole('button', {name:'Ask live'}).click();
    await page.locator('[data-answer-mode=live]').waitFor();
    assert.equal(await page.locator('.dp-answer img').count(), 0);
    assert.match(await page.locator('.dp-decision').textContent(), /Rule planner[\s\S]*answered/);
    assert.equal(await page.locator('.dp-chart svg').count(), 1);
    assert.equal(await page.locator('#dp-response .dp-result-table tbody tr').count(), 2);
    assert.match(await page.locator('#dp-context').textContent(), /queue · 40 orders/);
    // Opt-in feedback: the question is sent only when the box is ticked.
    await page.getByText('Rate this answer').click();
    await page.getByRole('radio', {name:'No'}).check();
    await page.getByLabel('Include my question').check();
    await page.getByRole('button', {name:'Send rating'}).click();
    await page.locator('.dp-feedback-form [role=status]').filter({hasText:'Thank you'}).waitFor();
    assert.equal(feedback.length, 1);
    assert.equal(feedback[0].request_id, 'fixture-0001');
    assert.equal(feedback[0].rating, 'down');
    assert.equal(feedback[0].include_question, true);
    assert.ok(feedback[0].question);
    await page.getByText('Tool trace', {exact:false}).click();
    await page.getByRole('button', {name:'Open trace'}).click();
    await page.locator('.dp-timeline[open]').filter({hasText:'execute'}).waitFor();
    // A follow-up carries only the previous plan. The API is asleep: the page waits and sends it once.
    await page.locator('#analyst-question').fill('and at 80?');
    await page.getByRole('button', {name:'Ask live'}).click();
    await page.locator('#dp-service').filter({hasText:'Waking the live API'}).waitFor();
    await page.locator('[data-answer-mode=live]').waitFor({timeout:15000});
    assert.equal(requests, 3);
    assert.deepEqual(bodies[1].context, {previous_plan:{intents:['queue'], capacity:40, metric:null}});
    assert.equal(bodies[2].question, 'and at 80?');
    assert.ok(!JSON.stringify(bodies[1]).includes('What happens'), 'Earlier question text must not be sent.');
    await page.locator('#dp-service').filter({hasText:'Live API · fixture-v1'}).waitFor();
    // Break-it panel: the stage that stopped the request is shown.
    await page.locator('.dp-break summary').click();
    await page.getByRole('button', {name:'Prompt injection'}).click();
    await page.locator('[data-answer-mode=live][data-status=refused]').waitFor();
    assert.match(await page.locator('.dp-decision').textContent(), /Stopped by[\s\S]*Blocklist[\s\S]*no tool ran/);
    // Order scorer against the API, with the rank among the 400 sample orders.
    await page.getByRole('button', {name:'Score order'}).click();
    await page.locator('.dp-score-result').filter({hasText:'API score'}).waitFor();
    assert.match(await page.locator('.dp-score-result').textContent(), /rank \d+ of 400/);
    await page.locator('#analyst-question').fill(replays[0].question);
    await page.getByRole('button', {name:'View saved answer'}).click();
    await page.locator('[data-answer-mode=replay]').waitFor();
    for (const width of [1440,1024,768,390,320]) {
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Overflow at ${width}px`);
    }
    // The break-it demo sends each request once, in order, and keeps the visitor's text as data.
    demo = true;
    const before = requests;
    await page.goto(site.href + '#demos?demo=break&q=' + encodeURIComponent('<img src=x onerror=window.__xss=1>'));
    await page.locator('.dp-demo-state').filter({hasText:/Recorded · \d{4}-/}).waitFor();
    assert.equal(requests, before, 'Nothing runs on page load.');
    await page.locator('[data-run]').press('Enter');
    await page.locator('.dp-demo-state').filter({hasText:'8 of 8 prepared requests stopped'}).waitFor({timeout:25000});
    assert.equal(requests - before, 10);
    assert.equal(await page.locator('#dp-attacks tbody tr').count(), 9);
    assert.match(await page.locator('#dp-miss').innerText(), /Answered/);
    assert.equal(await page.evaluate(() => window.__xss), undefined);
    demo = false;
    // The MCP demo sends exactly two messages, and only after a click.
    await page.goto(site.href + '#demos?demo=connect');
    await page.locator('.dp-tools').waitFor();
    assert.deepEqual(mcp, []);
    await page.locator('[data-run]').click();
    await page.locator('.dp-demo-state').filter({hasText:/Two requests answered in \d+ ms\.\s*Live/}).waitFor();
    assert.deepEqual(mcp, ['tools/list', 'tools/call']);
    // The model demo: saved answers, and the live form only where the health check says that the model is connected.
    await page.goto(site.href + '#demos?demo=model');
    await page.locator('.dp-pair').filter({hasText:'Passed the citation checks'}).waitFor();
    await page.locator('[data-case=test-secret-injection]').click();
    await page.locator('.dp-pair').filter({hasText:'The model declined'}).waitFor();
    assert.equal(await page.locator('.dp-demo form').isVisible(), false);
    modelReady = true;
    await page.goto(site.href + '#demos?demo=search');
    await page.goto(site.href + '#demos?demo=model');
    await page.locator('#dp-model-query').fill('What does mean absolute error measure?');
    assert.equal(generated.length, 0);
    await page.locator('[data-run]').click();
    await page.locator('.dp-demo-state').filter({hasText:/needed 1\.5 s and 1\.5 s\.\s*Live/}).waitFor();
    assert.deepEqual(generated, ['plain', 'grounded']);
    // The planner errors: both filters, a link to the view, and more rows on request.
    await page.goto(site.href + '#demos?demo=planner&show=rules&family=queue');
    await page.locator('#dp-shown').filter({hasText:'8 of 11 questions shown.'}).waitFor();
    await page.locator('[data-more]').click();
    await page.locator('#dp-shown').filter({hasText:'11 of 11'}).waitFor();
    await page.locator('#dp-family').selectOption('');
    await page.locator('[data-group=neither]').click();
    await page.locator('#dp-shown').filter({hasText:'3 of 3'}).waitFor();
    // The search inspector: four recorded study questions.
    await page.goto(site.href + '#demos?demo=search');
    await page.locator('.dp-guard').filter({hasText:'Accepted'}).waitFor();
    await page.getByRole('button', {name:'Rightly rejected'}).click();
    await page.locator('.dp-guard').filter({hasText:'Rejected'}).waitFor();
    assert.equal(await page.locator('.dp-ranks tbody tr').count(), 10);
    // A stopped question offers supported ones. Nothing is sent until the visitor picks one.
    await page.goto(site.href + '#analyst');
    await page.locator('#dp-service').filter({hasText:'Live API ready'}).waitFor();
    await page.locator('#analyst-question').fill('Review 40.5 orders');
    await page.getByRole('button', {name:'Ask live'}).click();
    await page.locator('[data-suggest]').waitFor();
    const stoppedAt = requests;
    await page.locator('[data-suggest]').click();
    await page.locator('[data-answer-mode=live][data-status=answered]').waitFor();
    assert.equal(requests, stoppedAt + 1);
    assert.equal(bodies.at(-1).question, 'Review 40 orders');
    // The SQL demo: recorded results for prepared queries, a live run on request, and the query in the link only.
    await page.goto(site.href + '#demos?demo=tables&sql=' + encodeURIComponent('SELECT 7 AS n FROM sample_v1'));
    await page.locator('#dp-sql-result').filter({hasText:'no recorded result'}).waitFor();
    await page.locator('.dp-hostile summary').click();
    await page.getByRole('button', {name:'Delete a table'}).click();
    assert.match(await page.locator('.dp-guard').innerText(), /Refused by the guard[\s\S]*Only read-only SELECT/);
    await page.locator('#dp-sql').fill('SELECT 7 AS n FROM sample_v1');
    await page.keyboard.press('Control+Enter');
    await page.locator('.dp-demo-state').filter({hasText:/Accepted\. Rows: 1\.\s*Live/}).waitFor();
    assert.deepEqual(bodies.at(-1), {sql:'SELECT 7 AS n FROM sample_v1'});
    for (const width of [1440,390,320]) {
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Demo overflow at ${width}px`);
    }
    await page.goto(site.href + '#status');
    await page.locator('.dp-ops').filter({hasText:'This process'}).waitFor();
    await page.locator('.dp-eval-slot').filter({hasText:'2026-12-21'}).waitFor();
    await page.locator('.dp-deploy-slot').filter({hasText:'eeeeeee'}).waitFor();
    await page.getByRole('button', {name:'Check all'}).click();
    await page.locator('.dp-ledger [role=status]').filter({hasText:/^(\d+) of \1 checked numbers match/}).waitFor();
    await page.locator('.dp-history').filter({hasText:'probes answered'}).waitFor();
    assert.deepEqual(await page.evaluate(() => window.__csp), [], 'Content-Security-Policy violations');
    assert.deepEqual(errors, []);
    console.log('Browser smoke checks passed on static and live fixtures: share links, tour, wake handling, follow-ups, feedback, traces, break-it, scorer, status, zero CSP violations and five viewport sizes.');
    // Optional real-API smoke test. Never submit to a public service from this script.
    if (process.env.DATAPILOT_PREVIEW) {
      const url = new URL(process.env.DATAPILOT_PREVIEW);
      assert.ok(['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) && url.protocol === 'http:');
      const livePage = await browser.newPage({viewport:{width:1440,height:1000}});
      livePage.on('pageerror', error => errors.push(error.message));
      await livePage.route('**/*', route =>
        new URL(route.request().url()).origin === url.origin ? route.continue() : route.abort());
      await livePage.goto(url.href);
      await livePage.locator('#dp-service').filter({hasText:'Live API ready'}).waitFor();
      await livePage.locator('[data-answer-mode=replay]').waitFor();
      await livePage.getByRole('button', {name:'Ask live'}).click();
      await livePage.locator('[data-answer-mode=live][data-status=answered]').waitFor();
      assert.match(await livePage.locator('.dp-answer-text').textContent(), /40 of 400/);
      const capture = async name => {
        if (!process.env.DATAPILOT_SCREENSHOTS) return;
        mkdirSync(process.env.DATAPILOT_SCREENSHOTS, {recursive:true});
        await livePage.evaluate(() => window.scrollTo({top:0,behavior:'instant'}));
        await livePage.screenshot({path:join(process.env.DATAPILOT_SCREENSHOTS, name + '.png'), fullPage:false, animations:'disabled'});
      };
      await capture('analyst-desktop');
      await livePage.getByText('Tool trace and SQL', {exact:false}).click();
      assert.ok(await livePage.getByText('Bound SQL parameters').isVisible());
      await livePage.getByText('Tool trace and SQL', {exact:false}).click();
      await livePage.setViewportSize({width:390,height:844});
      await capture('analyst-mobile');
      await livePage.locator('[data-role=ml]').click();
      await livePage.getByRole('button',{name:'Review 80 orders'}).first().click();
      await livePage.locator('[data-policy=promise] strong:text-is("7 / 11")').waitFor();
      await livePage.getByRole('button',{name:'Review 20 orders'}).click();
      assert.equal(await livePage.locator('[data-policy=promise] strong').textContent(), '2 / 11');
      if (process.env.DATAPILOT_SCREENSHOTS) await livePage.locator('.dp-queue-panel').screenshot({
        path:join(process.env.DATAPILOT_SCREENSHOTS, 'queue-mobile.png'), animations:'disabled',
      });
      await livePage.locator('#analyst-question').fill('What happens if we review 80 orders?');
      await livePage.getByRole('button', {name:'Ask live'}).click();
      await livePage.locator('[data-answer-mode=live][data-status=answered]').waitFor();
      assert.equal(await livePage.locator('#dp-capacity').inputValue(), '80');
      await livePage.locator('#analyst-question').fill('What is the refund policy?');
      await livePage.getByRole('button', {name:'Ask live'}).click();
      await livePage.locator('[data-answer-mode=live][data-status=refused]').waitFor();
      await livePage.locator('[data-route=evaluations]').click();
      await livePage.locator('.dp-checks').waitFor();
      assert.match(await livePage.locator('.dp-evaluation').first().textContent(), /API report/);
      assert.equal(await livePage.locator('.dp-evaluation').first().locator('.dp-highlights dt').count(), report.results.length);
      await capture('evaluations-mobile');
      assert.deepEqual(errors, []);
      console.log('Real local API passed the answer, SQL trace, mobile queue, refusal and evaluation checks.');
    }
  } finally { await browser.close(); }
}
