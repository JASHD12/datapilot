/**
 * Type-check the browser modules with their JSDoc types: node scripts/typecheck_web.mjs
 *
 * TypeScript cannot resolve `./ui.js?v=…`, so it reads a temporary copy without the cache stamps.
 */
import {spawnSync} from 'node:child_process';
import {copyFileSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const copy = mkdtempSync(join(tmpdir(), 'datapilot-types-'));
try {
  mkdirSync(join(copy, 'frontend'));
  copyFileSync(join(root, 'tsconfig.json'), join(copy, 'tsconfig.json'));
  for (const name of readdirSync(join(root, 'frontend')).filter(file => /\.(js|d\.ts)$/.test(file))) {
    const text = readFileSync(join(root, 'frontend', name), 'utf8');
    // The recorded generation study pins these two files, so they cannot take annotations.
    const prefix = ['generation-core.js', 'semantic-search.js'].includes(name) ? '// @ts-nocheck\n' : '';
    writeFileSync(join(copy, 'frontend', name), prefix + text.replace(/(\.js)\?v=[\w.-]+/g, '$1'));
  }
  const tsc = join(root, 'node_modules', '.bin', 'tsc');
  const result = spawnSync(tsc, ['-p', copy], {cwd: copy, encoding: 'utf8'});
  if (result.error) throw result.error;
  process.stdout.write(result.stdout + result.stderr);
  console.log(result.status ? 'Type check failed.' : 'Browser types agree.');
  process.exitCode = result.status ?? 1;
} finally {
  rmSync(copy, {recursive: true, force: true});
}
