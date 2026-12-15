# Release the DataPilot operations analyst

A single public Docker Space can serve the interface and the API on the same origin. This is the shortest path to a live analyst. The existing [Cloudflare Pages demo](https://jashdeep-datapilot.pages.dev) can point to that service once it passes the release checks. Its separate Research generation endpoint still uses a Cloudflare Workers AI binding.

**Check hosting eligibility before spending money.** [Hugging Face's hardware guidance](https://huggingface.co/docs/hub/spaces-overview#hardware-resources) lists no hourly charge for CPU Basic and requires a paid plan to create a new compute-backed Space. Prefer an eligible existing account or an existing dedicated public Docker Space. Stop before buying or upgrading anything. Keep any hosting fees and training costs together under the project's €30 total budget. A local package or an inactive deployment workflow does not establish that the service is live.

## Verify the candidate locally

Run from the repository root with Python 3.12 and Node 22. Start with a new virtual environment and empty staging directories. Use a fresh path for each build. Staging refuses to overwrite an existing release.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-semantic.lock
python -m pip install --no-deps -e .
python -m pip check
python -m pytest -q
python scripts/build_public.py --check
python scripts/build_browser_sample.py --check
python scripts/check_research.py
python scripts/evaluate_analyst.py --check
npm ci
npm run test:browser
python scripts/package_release.py space --out artifacts/space
python scripts/package_release.py space --out artifacts/space --verify
```

The Space package contains the public assets, a fixed list of Python modules, dependency locks, the checked model downloader, the Docker build instructions and the Space README. It excludes the local upload application, the raw archive, arbitrary SQL runner, evaluation inputs outside the public reports, private documents, caches, local checkpoints, and credentials. No GGUF planner is promoted in this release. The app advertises its active planner through `/v1/analyst/version`.

Each release manifest records SHA-256 digests for files and index inputs, the corpus fingerprint, encoder and reranker revisions, the chosen retrieval method, planner ID and app version. A content digest identifies the release. The Space build checks those inputs again and downloads the pinned E5 and cross-encoder files into the image. No model is downloaded in response to a visitor's question. The loader verifies the model files against the hashes in the released source.

With Docker running, check a Linux image using the staged files. The process runs as UID 1000 and listens on 7860, as specified by the [Docker Space configuration](https://huggingface.co/docs/hub/spaces-sdks-docker). The first build needs internet access to install the pinned packages and fetch the model weights.

```sh
docker build -t datapilot:release artifacts/space
docker run --rm -d --name datapilot-release -p 127.0.0.1:7860:7860 datapilot:release
python scripts/smoke_release.py --url http://127.0.0.1:7860 \
  --manifest artifacts/space/release-manifest.json --wait 180
docker stop datapilot-release
```

The smoke check waits for the expected release digest, verifies version, planner, retrieval and a saved reference prediction, then asks about reviewing 40 orders. It checks the reviewed count, 1 logistic hit, 6 shortest-promise hits and source evidence. The evidence query must return a citation through the selected retriever. A refund policy question must be refused without a tool call. The evaluation endpoint must return a report. A response from a previous deployment fails the check. The queue result describes 400 sampled orders and has no implication for prevented delays or actual savings.

To run the same public routes outside Docker, use the commands below. This downloads pinned weights locally. Running without `DATAPILOT_RETRIEVAL_DIR` uses the BM25 fallback, which is intentionally distinguishable from the full image in the version endpoint.

```sh
python scripts/benchmark_analyst_retrieval.py --download-models-only
DATAPILOT_LOG_PREDICTIONS=0 DATAPILOT_RETRIEVAL_DIR="$PWD/artifacts" \
  uvicorn datapilot.analyst.api:create_public_app --factory --host 127.0.0.1 --port 7860
```

## Publish the public Docker Space

1. Open [Create a Space](https://huggingface.co/new-space) under the eligible account. Choose a dedicated name such as `datapilot-api`, SDK **Docker**, template **Blank**, hardware **CPU Basic** and visibility **Public**. Leave storage upgrades and paid accelerators off. Record the repository identifier, for example `YOUR_ACCOUNT/datapilot-api`. An initialized blank Space may have no working app until the first release.
2. In [Hugging Face token settings](https://huggingface.co/settings/tokens), create a [fine-grained token](https://huggingface.co/docs/hub/security-tokens) with read and write access restricted to that Space. Keep it out of the repository, browser configuration and build arguments.
3. In the GitHub repository, open **Settings → Secrets and variables → Actions**. Save the token as the repository **secret** `HF_TOKEN`. Set the repository **variable** `HF_SPACE` to the identifier above. Once the reviewed workflow reaches main, set `DEPLOY_API` to `true` for publication on matching pushes to main and manual runs from main.
4. After the reviewed implementation reaches main, open **Actions → Deploy API (Hugging Face Space) → Run workflow** on main. Leave `rollback_sha` empty for the current version. This runs tests and local container checks first. It writes one commit based on the observed Space head, preserving history. A concurrent change or unmanaged file stops publication. Use a dedicated Space rather than deleting unrelated files.
5. The workflow discovers the Space's public host and allows up to 20 minutes for the release checks. Save the successful run URL, GitHub commit, Space commit, public origin and the `space-release-manifest` artifact. Open the public origin in a fresh browser, submit a question, inspect its evidence, and check the evaluations tab. The URL to share is the HTTPS hostname ending in `.hf.space`. [CPU Basic can sleep](https://huggingface.co/docs/hub/spaces-gpus#set-a-custom-sleep-time). A cold start can outlast the first browser request. Saved examples remain available on Pages.

For a one-off first deployment from a tested `codex/` branch, the repository owner can select that branch in the manual deployment workflow and type the exact `HF_SPACE` value into `confirm_space`. Leave `rollback_sha` empty. This route runs the complete test, staging and container checks without enabling automatic main releases. Keep `DEPLOY_API` unset until the reviewed workflow is on main. The checkout already needs an API workflow on the default branch for manual dispatch.

The public image binds to `0.0.0.0:7860`, sets `DATAPILOT_ROOT=/app`, loads the release from `/app/release-manifest.json` and uses `/app/artifacts` for inference. Prediction logging is off. Leave model modes and local bundle overrides unset. The default CORS list includes the existing Pages origin. If using another origin, set the Space variable `DATAPILOT_CORS_ORIGINS` to a comma-separated list of exact HTTPS origins including the original site where needed. Keep `DATAPILOT_RATE_LIMIT` at a bounded value, initially `60/minute`. No provider API token is needed for the analyst.

## Connect the existing Cloudflare Pages site

Use this step after the API check passes. The Pages workflow skips when the API origin is absent. A Space alone already hosts the analyst UI.

1. In GitHub Actions settings, set repository variable `ANALYST_API_URL` to the verified public origin, for example `https://your-account-datapilot-api.hf.space`. Use the actual host reported by Hugging Face. The builder rejects credentials, paths, query strings and fragments. The origin is public. Never put a secret there.
2. Follow [Cloudflare's CI upload guide](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/) to configure the **secrets** `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` for the existing `jashdeep-datapilot` Pages project. Restrict the token to Pages editing in the appropriate account. Keep the existing Workers AI binding named `AI` if live Research generation is desired. That feature has its own [usage limits](https://developers.cloudflare.com/workers-ai/platform/pricing/). The analyst makes no Workers AI calls.
3. Set **variable** `DEPLOY_WEB=true`, then run **Deploy web (Cloudflare Pages)** from main. The job checks both the saved data and browser suite, generates the Worker and routes, edits only the staged site configuration, verifies its manifest and uploads `dist`. The two Worker routes handle legacy generation. Live analyst requests go directly to the configured Space. Questions may be processed by that host. Submit only public, nonsensitive text.
4. Verify `/site-config.json`, `/release-manifest.json`, a live question, a refusal, an evidence link and a saved replay. Confirm that disconnecting the API produces a visible error and a separate replay option, never a silently substituted live result. Check `/api/generation-health` separately if the optional legacy binding is enabled.

A local Pages package can be built without credentials. Omitting `--api-url` leaves the hosted static site in replay mode. On localhost and `.hf.space`, the analyst expects a same-origin API.

```sh
python scripts/package_release.py web --out dist --api-url "$ANALYST_API_URL"
python scripts/package_release.py web --out dist --verify
```

## Roll back and investigate

- **Space.** Find the full 40-character GitHub SHA for a successful main release and its manifest. Dispatch **Deploy API (Hugging Face Space)** from main with that SHA in `rollback_sha`. The workflow requires an ancestor of the current main branch, then rebuilds and tests that revision before publishing a new Space commit. Verify that the returned release ID matches the saved manifest. A rollback target must already contain the release builder. A provider outage or unavailable model download can also stop a rebuild.
- **Pages.** In Workers & Pages, open the project, choose Deployments and [roll back to an earlier successful production deployment](https://developers.cloudflare.com/pages/configuration/rollbacks/). Check its public API origin and the restored manifest. Pages and Space history are independent.
- **If deployment fails.** Record the last working digest and failing workflow step. A ready old release is distinguishable by its digest. Inspect build logs for the first dependency, download or checksum failure. Confirm that the Space is public, uses the Docker SDK and listens on 7860. Resolve unexpected files and duplicate deployments explicitly. Do not bypass checksum errors. Disable the relevant `DEPLOY_*` gate before unrelated main pushes if a rollback must remain pinned.

Application code is MIT licensed. The historical [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and derived public artifacts retain [their attribution and CC BY-NC-SA 4.0 terms](../frontend/DATA_LICENSE.txt). The app is an independent noncommercial portfolio demonstration.
