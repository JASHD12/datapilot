/** Code a visitor can paste into a terminal, a Python file or a JavaScript file to repeat a request. */
import {esc, nearest} from './ui.js?v=0.10.0-5c61732c';

/** The public API, for copies of the site without their own. */
export const PUBLIC_API = 'https://jash700-datapilot-api.hf.space';

/** Inside single quotes a shell changes nothing, so only the quote itself needs care. */
const shell = text => `'${text.replaceAll("'", "'\\''")}'`;

/** JSON strings and numbers are valid Python; null, true and false are not. */
function python(value) {
  if (value === null) return 'None';
  if (value === true) return 'True';
  if (value === false) return 'False';
  if (Array.isArray(value)) return `[${value.map(python).join(', ')}]`;
  if (typeof value === 'object') {
    return `{${Object.entries(value)
      .map(([key, item]) => `${JSON.stringify(key)}: ${python(item)}`)
      .join(', ')}}`;
  }
  return JSON.stringify(value);
}

/**
 * @param {string} url Address of the route.
 * @param {object} body The JSON body to send.
 * @returns {Record<'curl' | 'Python' | 'JavaScript', string>}
 */
export function snippets(url, body) {
  return {
    curl: `curl -sS ${shell(url)} \\
  -H 'Content-Type: application/json' \\
  -d ${shell(JSON.stringify(body))}`,
    Python: `import json
from urllib.request import Request, urlopen

body = ${python(body)}
request = Request(
    ${JSON.stringify(url)},
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urlopen(request, timeout=60) as response:
    print(json.dumps(json.load(response), indent=2))`,
    JavaScript: `const response = await fetch(${JSON.stringify(url)}, {
  method: "POST",
  headers: {"Content-Type": "application/json"},
  body: JSON.stringify(${JSON.stringify(body)}),
});
console.log(JSON.stringify(await response.json(), null, 2));`,
  };
}

/** One block with a copy button for each language. */
export const snippetMarkup = (url, body) =>
  Object.entries(snippets(url, body))
    .map(
      ([name, code]) => `<div class="dp-snippet"><div class="dp-row"><b>${name}</b>
        <button type="button" class="dp-link" data-copy-code aria-label="Copy ${name} code">Copy</button></div>
        <pre tabindex="0">${esc(code)}</pre></div>`,
    )
    .join('');

/** Copy the code of the pressed block. When the clipboard is blocked, select it instead. */
export async function copyCode(event) {
  const button = nearest(event, '[data-copy-code]');
  if (!button) return;
  const code = button.closest('.dp-snippet').querySelector('pre');
  try {
    await navigator.clipboard.writeText(code.textContent);
    button.textContent = 'Copied';
  } catch {
    window.getSelection().selectAllChildren(code);
    button.textContent = 'Selected. Copy with the keyboard.';
  }
}
