/**
 * Save the rendered HTML of every route, for comparing the page before and after a refactoring.
 *
 *   node scripts/snapshot_routes.mjs --out /tmp/before     then change code, then
 *   node scripts/snapshot_routes.mjs --out /tmp/after && diff -r /tmp/before /tmp/after
 *
 * The analyst API stays off. The workbench is saved twice: as the public replay and as the local app
 * with a stubbed workspace API. Cache stamps, dates, durations and runs of white space are normalised.
 * PLAYWRIGHT_MODULE and CHROME_EXECUTABLE work as in test_analyst_browser.mjs.
 */
import {createServer} from 'node:http';
import {mkdirSync, writeFileSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import {extname, join, normalize} from 'node:path';
import {parseArgs} from 'node:util';

const {values: options} = parseArgs({options: {
  dir: {type: 'string', default: 'frontend'}, out: {type: 'string'},
}});
if (!options.out) throw new Error('--out must name a folder.');
mkdirSync(options.out, {recursive: true});
const TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2'};
const read = name => readFile(join(options.dir, name));

function start(local) {
  const server = createServer(async (request, response) => {
    const path = normalize(new URL(request.url, 'http://x').pathname);
    const json = value => response.writeHead(200, {'Content-Type': 'application/json'}).end(JSON.stringify(value));
    if (local) {
      if (path === '/site-config.json') return json({...JSON.parse(await read(path)), workspace_api: true});
      if (path === '/api/workspace') return json(JSON.parse(await read('demo-snapshot.json')));
      if (path === '/api/models/train' || path === '/api/segments' || path === '/api/forecast') return json({ok: true});
      if (path === '/api/knowledge/search') return json({results: [{source: 'notes.md', text: 'A stored passage.', score: 0.5}]});
      if (path === '/api/assistant') return json({answer: 'A stored answer.', citations: [], tool_trace: []});
    }
    try {
      const body = await read(path === '/' ? 'index.html' : path);
      response.writeHead(200, {'Content-Type': TYPES[extname(path)] || 'text/html'}).end(body);
    } catch { response.writeHead(404).end(); }
  });
  return new Promise(resolve => server.listen(0, 'localhost', () => resolve(server)));
}

const choose = (selector, value) => page => page.selectOption(selector, value);
const click = selector => page => page.locator(selector).first().click();
const send = (form, field, value) => async page => {
  if (field) await page.fill(`[data-form="${form}"] [name="${field}"]`, value);
  await page.locator(`[data-form="${form}"]`).evaluate(element => element.requestSubmit());
};
const views = {
  analyst: [[], [click('[data-shortcut="2"]')], [click('.dp-queue-panel [data-count="80"]')]],
  evaluations: [[]],
  status: [[]],
  'project?view=ai': [[]], 'project?view=ml': [[]], 'project?view=data': [[]], 'project?view=software': [[]],
  project: [[]],
  explore: [[], [click('[data-choice="window"][data-value="365"]')]],
  models: [[], [send('predict-order')], [send('train-classification')], [send('train-regression')]],
  forecast: [[], [click('[data-action="view-forecast"]')]],
  segments: [[]],
  reviews: [[], [send('review-search', 'query', 'atraso')]],
  knowledge: [[], [send('search', 'query', 'late delivery')]],
  ask: [[], [send('ask', 'question', 'Summarize the forecast')], [click('[data-action="combined-report"]')]],
  studies: [[], [choose('[data-study-control="studyCohort"]', 'novel_text_test')]],
  'studies?study=retrieval': [[], [choose('[data-study-control="studyRetrievalMethod"]', 'dense')], [click('[data-action="load-semantic"]')]],
  'studies?study=generation': [[], [choose('[data-study-control="studyGenerationMethod"]', 'plain')], [click('[data-action="load-generation"]')]],
};
const localViews = {
  explore: [[], [click('[data-action="reset-demo"]')]],
  models: [[], [send('train-classification')], [send('train-regression')]],
  forecast: [[], [send('forecast')]],
  segments: [[], [click('[data-action="run-segments"]')]],
  reviews: [[]],
  knowledge: views.knowledge,
  ask: views.ask,
};
const normal = text => text.replace(/\?v=[\w.-]+/g, '').replace(/localhost:\d+/g, 'localhost')
  .replace(/\d{4}-\d\d-\d\dT[\d:.]+Z/g, 'TIME').replace(/\d[\d.,]* ?(ms|seconds)\b/g, 'N $1')
  .replace(/("(?:elapsed|duration|training|runtime)\w*":) [\d.]+/g, '$1 N')
  .replace(/\s+/g, ' ').replace(/></g, '>\n<').trim() + '\n';

const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const browser = await chromium.launch({executablePath: process.env.CHROME_EXECUTABLE});
const problems = [];
async function save(origin, prefix, [route, variants]) {
  for (const [index, steps] of variants.entries()) {
    const name = `${prefix}-${route.replace(/\W+/g, '-')}-${index}`;
    const page = await browser.newPage({viewport: {width: 1366, height: 900}});
    page.setDefaultTimeout(5000);
    page.on('pageerror', error => problems.push(`${name}: ${error.message}`));
    await page.route(url => url.origin !== origin && url.protocol.startsWith('http'), request => request.abort());
    await page.route(/\/(ready|v1\/|api\/generat)/, request => request.fulfill({status: 404, body: ''}));
    await page.goto(`${origin}/#${route}`, {waitUntil: 'networkidle'});
    await page.waitForTimeout(300);
    try { for (const step of steps) await step(page); } catch (error) { problems.push(`${name}: ${error.message.split('\n')[0]}`); }
    await page.waitForTimeout(steps.length ? 1500 : 100);
    const html = await page.evaluate(() => {
      document.querySelectorAll('#dp-service, .dp-share-field').forEach(node => node.remove());
      return [document.title, location.hash, document.querySelector('.main-shell').outerHTML, document.querySelector('#toast').outerHTML,
        document.activeElement.id || document.activeElement.tagName].join('\n<hr>');
    });
    writeFileSync(join(options.out, name + '.html'), normal(html));
    await page.close();
  }
}
for (const local of [false, true]) {
  const server = await start(local);
  const origin = `http://localhost:${server.address().port}`;
  // Four pages at a time keep the run short without starving the training worker.
  const queue = Object.entries(local ? localViews : views);
  await Promise.all(Array.from({length: 4}, async () => {
    while (queue.length) await save(origin, local ? 'local' : 'public', queue.shift());
  }));
  server.close();
}
await browser.close();
if (problems.length) { console.log(problems.join('\n')); process.exitCode = 1; }
