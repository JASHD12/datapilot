/** The live demos. Each one is a module that loads when it is opened. Nothing runs until a visitor starts it. */
import {publicData, showConnection} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {esc} from './ui.js?v=0.10.0-5c61732c';

/** @type {Record<string, {name: string, load: () => Promise<{mount: (root: HTMLElement, context: any) => void}>}>} */
const demos = {
  break: {name: 'Try to break it', load: () => import('./demo-break.js?v=0.10.0-5c61732c')},
  tables: {name: 'Query the tables', load: () => import('./demo-tables.js?v=0.10.0-5c61732c')},
  connect: {name: 'Connect your tools', load: () => import('./demo-connect.js?v=0.10.0-5c61732c')},
  search: {name: 'Inspect the search', load: () => import('./demo-search.js?v=0.10.0-5c61732c')},
  model: {name: 'Model with evidence', load: () => import('./demo-model.js?v=0.10.0-5c61732c')},
  planner: {name: 'Planner errors', load: () => import('./demo-planner.js?v=0.10.0-5c61732c')},
};

/**
 * @param {HTMLElement} root
 * @param {import('./types.d.ts').PageContext} context
 */
export function mount(root, context) {
  const {indicator, base, signal, share} = context;
  const open = demos[share.demo] ? share.demo : 'break';
  root.innerHTML = `<header class="dp-heading"><div><div class="eyebrow">Live demos</div>
      <h1>${esc(demos[open].name)}</h1></div></header>
    <nav class="dp-demo-tabs" aria-label="Live demos">${Object.entries(demos)
      .map(
        ([key, {name}]) =>
          `<a href="#demos?demo=${key}" data-tab="${key}"${key === open ? ' aria-current="page"' : ''}>${esc(name)}</a>`,
      )
      .join('')}</nav>
    <section class="dp-card dp-demo" tabindex="-1" aria-label="${esc(demos[open].name)}"
      aria-busy="true"><p>Loading the recorded result…</p></section>
    ${publicData}`;
  /** @type {HTMLElement} */
  const card = root.querySelector('.dp-demo');
  showConnection(indicator, base ? 'Recorded results' : 'Static replay', true);
  const info = base
    ? readJSON(base + '/v1/analyst/version', {signal, timeout: 8000}).catch(() => null)
    : Promise.resolve(null);
  Promise.all([demos[open].load(), readJSON('./demo-records.json', {signal}).catch(() => ({}))])
    .then(([demo, records]) => {
      if (signal.aborted) return;
      card.innerHTML = '';
      demo.mount(card, {...context, record: records[open]});
      card.removeAttribute('aria-busy');
      return info;
    })
    .then(version => {
      if (signal.aborted || !version?.version) return;
      showConnection(indicator, `API connected · v${version.version}`);
      // The server decides whether visitor SQL and MCP run at all.
      for (const [key, on, name] of [
        ['tables', version.sql_sandbox, 'Visitor SQL'],
        ['connect', version.mcp, 'The MCP endpoint'],
      ]) {
        if (on !== false) continue;
        root.querySelector(`[data-tab=${key}]`).remove();
        if (open !== key) continue;
        card.querySelector('[data-run]').setAttribute('disabled', '');
        card.querySelector('[role=status]').textContent =
          `${name} is switched off on this server. Recorded results stay.`;
      }
    })
    .catch(() => {
      if (signal.aborted) return;
      card.removeAttribute('aria-busy');
      card.textContent = 'This demo could not be loaded. Check the connection, then reload.';
    });
}
