/** Run with Node for network-free CI. Add --browser with Playwright installed for UI checks. */
import assert from 'node:assert/strict';
import {mkdirSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {analystOrigin, answerMarkup, comparisonMarkup, evaluationMarkup, readJSON, validAnswer} from '../frontend/analyst.js';
import {linearPredict, reviewQueue} from '../frontend/review-queue.js';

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
    const page = await browser.newPage({viewport:{width:1366,height:900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    let live = false, requests = 0;
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.hostname === 'analyst.hf.space') {
        if (route.request().method() === 'OPTIONS') return route.fulfill({status:204, headers:{
          'access-control-allow-origin':site.origin, 'access-control-allow-methods':'GET,POST', 'access-control-allow-headers':'content-type',
        }});
        const respond = options => route.fulfill({...options, headers:{'access-control-allow-origin':site.origin}});

        if (url.pathname === '/v1/analyst/version') return respond({json:{version:'0.6.0',model_version:'fixture-v1'}});
        if (url.pathname === '/v1/analyst/examples') return respond({json:{examples:replays}});
        if (url.pathname === '/v1/analyst/ask') {
          requests++;
          return requests === 1 ? respond({json:sampleAnswer}) : respond({status:503});
        }
      }
      if (url.hostname !== site.hostname) return route.abort();
      if (url.pathname === '/site-config.json') return route.fulfill({json:live ? configured : {}});
      const name = url.pathname.substring(1) || 'index.html';
      if (!/^[\w.-]+\.(js|css|html|json|svg|woff2)$/.test(name)) return route.fulfill({status:404});
      return route.fulfill({path:fileURLToPath(asset(name))});
    });
    await page.goto(site.href);
    await page.locator('[data-answer-mode=replay]').waitFor();
    await page.getByRole('button', {name:'Compare models', exact:true}).click();
    assert.equal(await page.locator('#analyst-question').inputValue(), 'Compare the delivery models.');
    await page.getByRole('button', {name:'Review 80 orders'}).click();
    assert.equal(await page.locator('[data-policy=promise] strong').textContent(), '7 / 11');
    await page.locator('#analyst-question').fill('A different question');
    await page.locator('#analyst-form button[type=submit]').click();
    assert.match(await page.locator('#dp-response').textContent(), /No saved answer matches/);
    assert.equal(requests, 0);
    await page.locator('[data-route=evaluations]').click();
    await page.locator('.dp-checks').waitFor();
    for (const width of [1440,390,320]) {
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Evaluation overflow at ${width}px`);
    }
    await page.getByRole('button', {name:'Toggle workbench'}).click();
    assert.ok(await page.locator('[data-route=models]').isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#nav-toggle').getAttribute('aria-expanded'), 'false');
    await page.setViewportSize({width:1366,height:900});
    await page.locator('[data-route=models]').click();
    await page.locator('.model-card').first().waitFor();
    // Check navigation, horizontal overflow and the mobile menu on all workbench routes.
    for (const route of ['models','forecast','segments','reviews','knowledge','ask','studies','project','explore']) {
      const link = page.locator(`[data-route="${route}"]`);
      if (await page.locator('#nav-toggle').isVisible()) {
        await page.locator('#nav-toggle').click();
      }
      await link.click();
      await page.locator(`[data-route="${route}"][aria-current="page"]`).waitFor({state:'attached'});
      await page.locator('main .workbench h1').first().waitFor();
      assert.equal(await page.locator('#nav-toggle').getAttribute('aria-expanded'), 'false');
      for (const width of [1366, 1024, 768, 390, 320]) {
        await page.setViewportSize({width,height:900});
        const documentWidth = await page.evaluate(() => document.documentElement.scrollWidth);
        assert.ok(documentWidth <= width, `${route} is ${documentWidth}px at ${width}px`);
        if (process.env.DATAPILOT_SCREENSHOTS && [1366,390].includes(width) && ['project','models','explore'].includes(route)) {
          mkdirSync(process.env.DATAPILOT_SCREENSHOTS, {recursive:true});
          await page.screenshot({path:join(process.env.DATAPILOT_SCREENSHOTS, route + '-' + width + '.png'), animations:'disabled'});
        }
      }
    }
    await page.setViewportSize({width:1366,height:900});
    live = true;
    await page.goto(site.href + '?live');
    await page.locator('#dp-service').filter({hasText:'Live API ready'}).waitFor();
    await page.locator('[data-answer-mode=replay]').waitFor();
    await page.getByRole('button', {name:'Ask live'}).click();
    await page.locator('[data-answer-mode=live]').waitFor();
    assert.equal(await page.locator('.dp-answer img').count(), 0);
    await page.getByRole('button', {name:'Ask live'}).click();
    await page.locator('#dp-service').filter({hasText:'unavailable'}).waitFor();
    assert.equal(await page.locator('.dp-answer').count(), 0);
    await page.getByRole('button', {name:'View saved answer'}).click();
    await page.locator('[data-answer-mode=replay]').waitFor();
    for (const width of [1440,1024,768,390,320]) {
      await page.setViewportSize({width,height:900});
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `Overflow at ${width}px`);
    }
    assert.deepEqual(errors, []);
    console.log('Browser smoke checks passed on static and live fixtures, including failure recovery and five viewport sizes.');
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
      await livePage.getByRole('button',{name:'Try the simulator'}).click();
      assert.equal(await livePage.locator('#dp-capacity').evaluate(el => el === document.activeElement), true);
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
      assert.match(await livePage.locator('.dp-evaluation').textContent(), /API report/);
      assert.equal(await livePage.locator('.dp-highlights dt').count(), report.results.length);
      await capture('evaluations-mobile');
      assert.deepEqual(errors, []);
      console.log('Real local API passed the answer, SQL trace, mobile queue, refusal and evaluation checks.');
    }
  } finally { await browser.close(); }
}
