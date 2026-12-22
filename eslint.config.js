// Rules that find defects. Formatting belongs to prettier.
const browser = ['AbortController', 'AbortSignal', 'Blob', 'FormData', 'URL', 'URLSearchParams', 'Worker', 'clearTimeout',
  'console', 'document', 'fetch', 'history', 'localStorage', 'location', 'matchMedia', 'navigator', 'requestAnimationFrame',
  'sessionStorage', 'setTimeout', 'window', 'self', 'performance', 'structuredClone', 'Option', 'Event', 'crypto', 'caches', 'Response',
  'Request', 'Headers', 'TextEncoder', 'TextDecoder', 'ReadableStream', 'indexedDB'];
const node = [...browser, 'process', 'Buffer', 'setInterval', 'clearInterval', 'PerformanceObserver', 'CSS', 'getComputedStyle'];
const globals = names => Object.fromEntries(names.map(name => [name, 'readonly']));
const rules = {
  'constructor-super': 'error', 'for-direction': 'error', 'getter-return': 'error', 'no-async-promise-executor': 'error',
  'no-class-assign': 'error', 'no-const-assign': 'error', 'no-constant-condition': 'error', 'no-control-regex': 'error',
  'no-debugger': 'error', 'no-dupe-args': 'error', 'no-dupe-class-members': 'error', 'no-dupe-else-if': 'error',
  'no-dupe-keys': 'error', 'no-duplicate-case': 'error', 'no-empty-pattern': 'error', 'no-ex-assign': 'error',
  'no-fallthrough': 'error', 'no-func-assign': 'error', 'no-global-assign': 'error', 'no-implied-eval': 'error', 'no-eval': 'error',
  'no-import-assign': 'error', 'no-invalid-regexp': 'error', 'no-irregular-whitespace': 'error', 'no-new-func': 'error',
  'no-new-native-nonconstructor': 'error', 'no-obj-calls': 'error', 'no-prototype-builtins': 'error', 'no-redeclare': 'error',
  'no-self-assign': 'error', 'no-self-compare': 'error', 'no-setter-return': 'error',
  'no-sparse-arrays': 'error', 'no-this-before-super': 'error', 'no-undef': 'error', 'no-unexpected-multiline': 'error',
  'no-unreachable': 'error', 'no-unsafe-finally': 'error', 'no-unsafe-negation': 'error', 'no-unsafe-optional-chaining': 'error',
  'no-unused-labels': 'error', 'no-useless-backreference': 'error', 'no-var': 'error', 'prefer-const': 'error',
  'require-yield': 'error', 'use-isnan': 'error', 'valid-typeof': 'error', eqeqeq: ['error', 'always', {null: 'ignore'}],
  'no-unused-vars': ['error', {ignoreRestSiblings: true, caughtErrors: 'none', varsIgnorePattern: '^_', argsIgnorePattern: '^_'}],
};
const size = {
  'max-len': ['error', {code: 140}],
  'max-lines': ['error', {max: 500}],
};
// The recorded generation study pins these four files by digest, so they keep their bytes.
const frozen = ['frontend/generation-core.js', 'frontend/semantic-search.js', 'cloudflare/generation-worker.js',
  'scripts/build_generation_worker.mjs'];

export default [
  {ignores: ['**/dist/**', 'artifacts/**', '**/*.d.ts', '.venv/**']},
  {files: ['frontend/*.js', 'cloudflare/*.js'], languageOptions: {globals: globals(browser)}, rules},
  {files: ['frontend/*.js'], ignores: frozen, rules: size},
  {files: ['scripts/*.mjs', 'eslint.config.js'], languageOptions: {globals: globals(node)}, rules},
];
