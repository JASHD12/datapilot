# Runbook

For the person on call (the owner). Each section: how you notice, what to check, what to do. Links point at the workflows and endpoints that already exist.

## Where to look first

| Question | Look at |
|---|---|
| Is it up? | Status page (`#status`), `GET /ready`, the `status` branch `summary.json` |
| What is it running? | `GET /ready` (`release_id`), `GET /v1/analyst/version`, the `prod-current` tag |
| How is it doing? | `GET /v1/ops/summary`: outcomes, latency quantiles, queue depth, planner mode, budget, breaker |
| What happened to one request? | `trace_id` in the response, then `GET /v1/traces/{trace_id}` (in-memory, recent requests only) |

## Uptime issue opened ("Analyst API failing status probes")

1. Open the Space page. If it shows *Building* or *Sleeping*, wait for the next probe; a Space that wakes within the probe timeout counts as up.
2. If it shows *Runtime error*, read the Space logs. A failed `/ready` after start usually means a hash check refused an asset: compare `release_id` from the last good deploy with the manifest on the Space.
3. If the last deploy is the cause, run **Deploy API** with `rollback_sha` set to the `prod-current` commit (`git rev-parse prod-current`).
4. Close the issue once three probes in a row succeed. Note the incident in `docs/GAMEDAY.md` if it taught you something.

## Site and API versions differ (issue labelled `version-mismatch`)

The uptime probe reads `version` from the site's `site-config.json` (the address comes from `live_url` in `frontend/site-config.json`) and from `GET /v1/analyst/version`, after the API has answered. A difference is not downtime: the probe still counts as answered, the availability figures do not change, and the status page shows both versions with a notice. The workflow opens one issue titled with both versions while none is open. A version that cannot be read shows as "unknown" and opens no issue.

- **Meaning:** visitors load a page from one release that talks to an API from another. Answers may still work, but the page can show fields or wording the API does not match.
- **Fix:** deploy the web site from the same commit as the API (**Deploy web**, which needs `DEPLOY_WEB=true` and the repository secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`), or roll the API back to the commit the site was built from. Do not change the version string to silence the notice. Close the issue once a probe reports one version.
- **A green Deploy web run is not a deploy.** Since `e17584d` (2026-12-20), the workflow only packages the site when either Cloudflare secret is empty. It skips the upload and the check after it, and still ends with success. It writes "Pages upload skipped" to the run's summary and a warning. Read the summary, or check whether the wrangler step ran, before closing a version issue.
- **Since 2026-12-22** both secrets exist, and a merge that changes the site uploads it (first in run 51120553483).

## Site does not answer (issue labelled `site-down`)

Each probe first requests the site's front page (the address comes from `live_url` in `frontend/site-config.json`) and records the result as `site_ok`; the API probe runs whatever the site does. A site that does not answer is not API downtime: the API's counts and availability figures do not change, and the status page shows a notice. After three probes in a row without an answer from the site, the workflow opens one issue labelled `site-down` while none is open.

- **Meaning:** visitors cannot load the page, although the API may answer.
- **Check:** open the address by hand. A Cloudflare 522 means the Pages project has no deployment at that address or the address points to the wrong project (F0b in [TASKS.md](TASKS.md)).
- **Fix:** run **Deploy web** on `main`, or point `live_url` back at the address that serves the site. Close the issue once a probe reports `site_ok`.

## Production release failed (issue from Deploy API)

The promote job already tried to roll back to `prod-current`. The issue says whether that worked.

- **Rolled back:** production runs the previous release. Fix forward on a branch; staging catches the same failure before production next time.
- **No `prod-current` tag** (first release after setup): run **Deploy API** with `rollback_sha` set to the last commit you know was good, then tag it: `git tag -f prod-current <sha> && git push -f origin refs/tags/prod-current`.

## Live evaluation regression (issue from Live evaluation)

1. Download the `eval-live` artifact. `regression` lists question ids; `stopped_reason` says whether the run was cut short (429, 503 or a timeout are capacity problems, not answer regressions).
2. If ids are listed and `llm_mode` is `off`, the live service disagrees with the rules in the repository: check that `release_id` matches the deployed commit. A mismatch means the Space runs an older or newer release than `main`.
3. If `llm_mode` is `on`, set `DATAPILOT_LLM_MODE=shadow` in the Space variables to take the model out of the answer path while you investigate. The rules keep answering.
4. Search questions: the local side runs with the same pinned retrieval models as the Space (`local_search_method` in the scorecard should be `rerank`). An item whose live search used another method is listed under `not_comparable`, not as a regression. If `not_comparable` lists search items, the models step of the workflow did not give the local run its models: fix that before reading the comparison (issue #38).

## Model API trouble

Symptoms: `/v1/ops/summary` shows `breaker: open` or `budget_remaining: 0`; answers fall back to rules with `decision.stage = budget`.

- Nothing to do for correctness: the fallback is the rule outcome.
- Budget spent early every day → raise `DATAPILOT_LLM_DAILY_CAP` only if the provider quota allows. The per-visitor cap (`DATAPILOT_LLM_DAILY_CAP_PER_VISITOR`, default 30) already stops one visitor from using it all.
- To switch the model off entirely: `DATAPILOT_LLM_MODE=off` and restart the Space.

## Live answers in "Model with evidence" stop

The site calls the model through the Workers AI binding `AI` of the Pages project. The API has no part in it. **Deploy web** asks the model one question twice after each upload (`scripts/check_live_model.mjs`).

- **The demo says that the shared allowance is exhausted, or the deploy shows a warning:** the free allowance of 10,000 neurons a day is used up, or the provider is down. The saved answers stay. The allowance starts again at 00:00 UTC. There is no limit for a single visitor, so one person can use it all.
- **The form is missing and the deploy log says "No model connected":** the binding is missing. Add it (H9 in [TASKS.md](TASKS.md)) and run **Deploy web** again.
- **The deploy fails at "Check the language model on the site":** the answer does not match what the page expects. The site is already uploaded. Read the assertion, then remove the binding if the fault is not found quickly.
- **To switch live answers off:** remove the binding in Cloudflare and run **Deploy web** again.

## Rate limiting looks shared

If many visitors get 429 at low traffic, check the `datapilot_rate_limit_keys` gauge in `/metrics`. One or two keys under real traffic means the proxy hop count is wrong: `DATAPILOT_PROXY_HOPS` (default 1 in the image) must equal the number of proxies in front of the app.

## Feedback storage

Feedback rows go to the private dataset named by `DATAPILOT_FEEDBACK_REPO`. A deletion request: find rows by `request_id` and remove them in a commit to that dataset; question text exists only in rows where the visitor ticked "include my question".

## Accepted vulnerabilities

`SECURITY.md` lists them. When Dependabot proposes a fixed version, merge it and delete the ids from `ci.yml` and the table.
