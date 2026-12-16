# 4. Keep the plain-JavaScript frontend

**Status:** accepted (v0.7). **Context:** a React + Vite rebuild was started on a side branch. The live site is vanilla ES modules, shipped through an allow-listed release package with a strict Content-Security-Policy.

**Decision.** Keep the live plain-JavaScript app and retire the React branch. New features (tour, share links, status, scorer) are separate ES modules with unit checks in `scripts/test_analyst_browser.mjs`.

**Consequences.** No build step, so the release allow-list and CSP stay simple. Type safety comes later through `// @ts-check` and JSDoc rather than a rewrite. `frontend/app.js` remains large; splitting it into route modules is open work.
