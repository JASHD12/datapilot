/**
 * Page quality gate: layout shift, time to the main content, transfer size and axe findings.
 *
 *   node scripts/check_web_quality.mjs [--dir frontend] [--runs 3] [--routes analyst,project] [--report]
 *
 * Serves the folder itself with gzip and no API, so it measures the static site in its first state.
 * Each value is the median of the runs. CHROME_EXECUTABLE and PLAYWRIGHT_MODULE work as in
 * test_analyst_browser.mjs. --report prints what moved and does not fail.
 */
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {extname, join, normalize} from 'node:path';
import {parseArgs} from 'node:util';
import {gzipSync} from 'node:zlib';

const {values: options} = parseArgs({options: {
  dir: {type: 'string', default: 'frontend'},
  runs: {type: 'string', default: '3'},
  routes: {type: 'string', default: 'analyst,evaluations,status,project,demos'},
  report: {type: 'boolean', default: false},
}});
const LIMITS = {cls: 0.1, lcp: 2500, firstRouteBytes: 300_000};
const PROFILES = {
  phone: {width: 390, height: 844, cpu: 4, kbps: 1600, latency: 150},
  desktop: {width: 1366, height: 768, cpu: 1, kbps: 10_000, latency: 40},
};
const TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2', '.txt': 'text/plain'};
const COMPRESSED = new Set(['.png', '.woff2']);

const cache = new Map();
const server = createServer(async (request, response) => {
  const path = decodeURIComponent(new URL(request.url, 'http://x').pathname);
  const name = normalize(path === '/' ? '/index.html' : path);
  const type = extname(name);
  try {
    if (!cache.has(name)) {
      const body = await readFile(join(options.dir, name));
      cache.set(name, COMPRESSED.has(type) ? body : gzipSync(body));
    }
    response.writeHead(200, {'Content-Type': TYPES[type] || 'application/octet-stream',
      ...(!COMPRESSED.has(type) && {'Content-Encoding': 'gzip'})}).end(cache.get(name));
  } catch {
    response.writeHead(404, {'Content-Type': 'text/plain'}).end('Not found');
  }
});
await new Promise(resolve => server.listen(0, 'localhost', resolve));
const origin = `http://localhost:${server.address().port}`;

const {chromium} = await import(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {default: AxeBuilder} = await import('@axe-core/playwright');
const launch = () => chromium.launch({executablePath: process.env.CHROME_EXECUTABLE});
const median = list => [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];

async function load(browser, profile, route, inspect) {
  const {width, height, cpu, kbps, latency} = PROFILES[profile];
  const context = await browser.newContext({viewport: {width, height}});
  const page = await context.newPage();
  // Only this server answers: no API, no probe summary, no CDN.
  await page.route(url => url.origin !== origin && url.protocol.startsWith('http'), request => request.abort());
  // A local origin counts as its own API, so the site is measured with an unreachable API. Other 404s are defects.
  const missing = [];
  page.on('response', response => { if (response.status() === 404) missing.push(new URL(response.url()).pathname); });
  await page.addInitScript(() => {
    window.quality = {cls: 0, lcp: 0, moved: []};
    const label = node => node?.nodeType === 1 ? node.tagName.toLowerCase() + (node.id ? '#' + node.id : '') +
      [...node.classList].slice(0, 2).map(c => '.' + c).join('') : String(node?.nodeName);
    new PerformanceObserver(list => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        window.quality.cls += entry.value;
        window.quality.moved.push({value: +entry.value.toFixed(3), at: Math.round(entry.startTime),
          nodes: entry.sources.map(s => `${label(s.node)} ${Math.round(s.previousRect.y)}→${Math.round(s.currentRect.y)}`)});
      }
    }).observe({type: 'layout-shift', buffered: true});
    new PerformanceObserver(list => { window.quality.lcp = list.getEntries().at(-1).startTime; })
      .observe({type: 'largest-contentful-paint', buffered: true});
  });
  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', {offline: false, latency,
    downloadThroughput: kbps * 125, uploadThroughput: kbps * 125});
  await cdp.send('Emulation.setCPUThrottlingRate', {rate: cpu});
  let bytes = 0;
  cdp.on('Network.loadingFinished', event => { bytes += event.encodedDataLength; });
  await page.goto(`${origin}/#${route}`, {waitUntil: 'networkidle'});
  await page.waitForTimeout(500);
  const {cls, lcp, moved} = await page.evaluate(() => window.quality);
  let findings = [];
  if (inspect) {
    await cdp.send('Emulation.setCPUThrottlingRate', {rate: 1});
    const result = await new AxeBuilder({page}).options({rules: {'target-size': {enabled: true}}}).analyze();
    findings = result.violations.filter(v => ['serious', 'critical'].includes(v.impact))
      .map(v => `${v.id}: ${v.nodes.slice(0, 3).map(n => n.target.join(' ')).join(', ')} (${v.nodes.length})`);
  }
  await context.close();
  return {cls, lcp, bytes, moved, findings, missing};
}

const routes = options.routes.split(',');
const failures = [];
const rows = (await Promise.all(Object.keys(PROFILES).map(async profile => {
  const browser = await launch();
  const out = [];
  for (const route of routes) {
    const runs = [];
    for (let i = 0; i < Number(options.runs); i += 1) runs.push(await load(browser, profile, route, i === 0));
    out.push({profile, route, cls: median(runs.map(r => r.cls)), lcp: median(runs.map(r => r.lcp)),
      bytes: median(runs.map(r => r.bytes)), first: runs[0]});
  }
  await browser.close();
  return out;
}))).flat();
server.close();

for (const {profile, route, cls, lcp, bytes, first} of rows) {
  const name = `${profile} #${route}`;
  console.log(`${name.padEnd(24)} shift ${cls.toFixed(3)}  main content ${Math.round(lcp)} ms  ${Math.round(bytes / 1000)} KB`);
  if (cls > LIMITS.cls) failures.push(`${name}: layout shift ${cls.toFixed(3)} is above ${LIMITS.cls}`);
  if (lcp > LIMITS.lcp) failures.push(`${name}: main content after ${Math.round(lcp)} ms, limit ${LIMITS.lcp}`);
  if (route === routes[0] && bytes > LIMITS.firstRouteBytes) failures.push(`${name}: ${bytes} bytes, limit ${LIMITS.firstRouteBytes}`);
  for (const finding of first.findings) failures.push(`${name}: axe ${finding}`);
  for (const path of new Set(first.missing)) if (!path.startsWith('/v1/') && path !== '/ready') failures.push(`${name}: 404 for ${path}`);
  if (options.report) for (const shift of first.moved) console.log('   ', shift.value, `${shift.at} ms`, shift.nodes.join(' | '));
}
if (failures.length) {
  console.log('\n' + failures.join('\n'));
  if (!options.report) process.exitCode = 1;
} else console.log('Page quality is within its limits.');
