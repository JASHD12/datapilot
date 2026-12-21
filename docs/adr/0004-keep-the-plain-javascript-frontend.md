# 4. Keep the plain-JavaScript frontend

**Status:** accepted (v0.7). **Context:** a React + Vite rebuild was started on a side branch. The live site is vanilla ES modules, shipped through an allow-listed release package with a strict Content-Security-Policy.

**Decision.** Keep the live plain-JavaScript app and retire the React branch. New features (tour, share links, status, scorer) are separate ES modules with unit checks in `scripts/test_analyst_browser.mjs`.

**Consequences.** No build step, so the release allow-list and CSP stay simple. Type safety comes later through `// @ts-check` and JSDoc rather than a rewrite. `frontend/app.js` remains large; splitting it into route modules is open work.

**Note, 2026-12-21.** The split is done. `app.js` keeps start-up and routing (it had 1,178 lines), and each page group is a module that loads when it is opened. `prettier`, ESLint and TypeScript's check of the JSDoc types run in `make check` and CI; there is still no build step. A module has at most 500 lines and a line at most 140 characters. Two modules, `generation-core.js` and `semantic-search.js`, are exempt: the recorded generation study pins their digests, so changing one byte would invalidate the record. TypeScript cannot resolve links with a cache stamp, so `scripts/typecheck_web.mjs` checks a temporary copy without the stamps.
