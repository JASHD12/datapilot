/** Use DataPilot from an AI client or from code: the MCP address, one real exchange and API snippets. */
import {number} from './analyst-ui.js?v=0.10.0-5c61732c';
import {readJSON} from './api-client.js?v=0.10.0-5c61732c';
import {proofLinks, reachApi, setSource} from './demo-parts.js?v=0.10.0-5c61732c';
import {copyCode, PUBLIC_API, snippetMarkup} from './snippets.js?v=0.10.0-5c61732c';
import {$, esc} from './ui.js?v=0.10.0-5c61732c';

/** The two requests of the demo. An AI client sends the same ones. */
export const REQUESTS = [
  {jsonrpc: '2.0', id: 1, method: 'tools/list'},
  {jsonrpc: '2.0', id: 2, method: 'tools/call', params: {name: 'simulate_review_queue', arguments: {capacity: 40}}},
];

const code = (label, text) => `<div class="dp-snippet"><div class="dp-row"><b>${esc(label)}</b>
    <button type="button" class="dp-link" data-copy-code aria-label="Copy ${esc(label)}">Copy</button></div>
    <pre tabindex="0">${esc(text)}</pre></div>`;

/** The tool list and the tool result, each with the full messages behind it. */
export function exchangeMarkup(exchanges) {
  const [list, call] = exchanges;
  const tools = list.response.result.tools;
  const out = call.response.result.structuredContent;
  const messages = ({request, response}) => `<details class="dp-detail"><summary>Request and response</summary>
    <p>POST /mcp</p><pre tabindex="0">${esc(JSON.stringify(request, null, 2))}</pre>
    <p>Response</p><pre tabindex="0">${esc(JSON.stringify(response, null, 2))}</pre></details>`;
  return `<h3>1. The client asks which tools exist</h3>
    <table class="dp-result-table dp-cases dp-tools"><thead><tr><th scope="col">Tool</th><th scope="col">What it returns</th></tr></thead>
      <tbody>${tools
        .map(
          tool =>
            `<tr><th scope="row"><code>${esc(tool.name)}</code></th><td data-label="Returns">${esc(tool.description)}</td></tr>`,
        )
        .join('')}</tbody></table>${messages(list)}
    <h3>2. It calls <code>${esc(call.request.params.name)}</code> with <code>${esc(
      JSON.stringify(call.request.params.arguments),
    )}</code></h3>
    <p>${esc(out.answer)}</p>${messages(call)}`;
}

/** @param {HTMLElement} root @param {import('./types.d.ts').DemoContext} context */
export function mount(root, context) {
  const {base, signal, record} = context;
  const api = base || PUBLIC_API;
  root.innerHTML = `<p class="dp-lead">Call the study tools from your own AI client or code. No account or key is needed. The tools only
      read published data and have the same limits as this site.</p>
    <h2>From an AI client, over MCP</h2>
    <p>The Model Context Protocol is a standard way for AI clients to call outside tools. Add this server to a client that
      supports remote servers over HTTP. Many clients read a configuration in this form; the file and the menu differ.</p>
    ${code('Server address', api + '/mcp')}
    ${code('Client configuration', JSON.stringify({mcpServers: {datapilot: {type: 'http', url: api + '/mcp'}}}, null, 2))}
    <p>Without a client, send the same two messages from this page:</p>
    <button class="button primary" type="button" data-run ${base ? '' : 'disabled'}>List the tools and call one</button>
    <div class="dp-row dp-demo-state"><p role="status"></p><span></span></div>
    <div id="dp-exchange"></div>
    <h2>From your code, over HTTP</h2>
    <p>Every answer on the analyst page offers this code for its own question. The <a href="${esc(api)}/docs" target="_blank"
      rel="noopener noreferrer">API documentation</a> describes each field.</p>
    ${snippetMarkup(api + '/v1/analyst/ask', {question: 'What happens if we review 40 orders?'})}
    ${proofLinks('src/datapilot/analyst/mcp_server.py', 'tests/test_mcp.py', 'docs/adr/0006-read-only-mcp-endpoint.md')}`;
  const run = $('[data-run]', root);
  const status = $('.dp-demo-state [role=status]', root);
  const source = $('.dp-demo-state span', root);
  const output = $('#dp-exchange', root);

  if (record) {
    output.innerHTML = exchangeMarkup(record.exchanges);
    setSource(source, record.recorded_at);
  }
  root.addEventListener('click', copyCode);
  run.addEventListener('click', async () => {
    run.disabled = true;
    try {
      if (await reachApi(context, status)) {
        const started = performance.now();
        const exchanges = [];
        for (const request of REQUESTS) {
          const response = await readJSON(base + '/mcp', {signal, timeout: 30000, body: request});
          if (!response.result || response.result.isError) throw new Error('The server did not return a result.');
          exchanges.push({request, response});
        }
        output.innerHTML = exchangeMarkup(exchanges);
        setSource(source, '');
        status.textContent = `Two requests answered in ${number(performance.now() - started, 0)} ms.`;
      }
    } catch (error) {
      if (signal.aborted) return;
      status.textContent = error.message;
    }
    run.disabled = false;
  });
}
