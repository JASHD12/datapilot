/** Run the code snippets the site offers: first against a server that records the body, then against --url. */
import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {createServer} from 'node:http';
import {promisify, parseArgs} from 'node:util';
import {snippets} from '../frontend/snippets.js';

const {values} = parseArgs({options: {url: {type: 'string'}}});
const run = promisify(execFile);
const commands = {
  curl: code => run('bash', ['-c', code]),
  Python: code => run('python3', ['-c', code]),
  JavaScript: code => run(process.execPath, ['--input-type=module', '-e', code]),
};
async function each(url, body, check) {
  await Promise.all(
    Object.entries(snippets(url, body)).map(async ([name, code]) => {
      const {stdout} = await commands[name](code);
      check(JSON.parse(stdout), name);
    }),
  );
}

const plan = {intents: ['queue'], capacity: 40, metric: null};
const bodies = [
  {question: 'What\'s the "late" rate, in $HOME or $(id)? `id` \\ \\n 100%'},
  {question: 'Quantos pedidos — é 📦?', language: 'pt'},
  {question: 'and at 80?', context: {previous_plan: plan}, flag: true, off: false},
];
const server = createServer(async (request, response) => {
  const parts = [];
  for await (const part of request) parts.push(part);
  response.setHeader('Content-Type', 'application/json');
  response.end(JSON.stringify({type: request.headers['content-type'], text: Buffer.concat(parts).toString()}));
});
await new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(undefined)));
try {
  const address = /** @type {import('node:net').AddressInfo} */ (server.address());
  for (const body of bodies) {
    await each(`http://127.0.0.1:${address.port}/`, body, (echo, name) => {
      assert.equal(echo.type, 'application/json', name);
      assert.deepEqual(JSON.parse(echo.text), body, name);
    });
  }
} finally {
  server.close();
}
console.log('The snippets send exactly the request they show.');

if (values.url) {
  const url = values.url.replace(/\/$/, '') + '/v1/analyst/ask';
  const quoted = {question: "How many orders were late? It's worth $5"};
  await each(url, {question: 'What happens if we review 40 orders?'}, (answer, name) => {
    assert.equal(answer.status, 'answered', name);
    assert.equal(answer.tools[0].result.promise_hits, 6, name);
  });
  await each(url, quoted, (answer, name) => assert.ok(answer.request_id && answer.decision, name));
  await each(url, {question: 'and at 80?', context: {previous_plan: plan}}, (answer, name) =>
    assert.equal(answer.plan.capacity, 80, name),
  );
  console.log('The API answers the snippets.');
}
