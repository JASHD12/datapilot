# Security policy

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting for this repository (Security → Report a vulnerability). Do not open a public issue for a suspected vulnerability. Expect an acknowledgement within seven days. This is a portfolio project run by one person on free hosting, so there is no bounty and no formal response-time commitment.

In scope: the public analyst API (`/v1/*`, `/ready`, `/metrics`), the static site, the release and deploy workflows, and anything that could expose secrets, run attacker-chosen SQL or code, or reach data beyond the published aggregates.

## What the service is designed to resist

See [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md). In short: questions become a typed plan; tools run fixed or statically guarded SQL over allow-listed aggregate tables only; model text never reaches the answer; question text never reaches logs or metrics; per-visitor rate limits use a salted hash of the client address that is never stored.

## Supply chain

- Python dependencies are pinned in `requirements.lock` and `requirements-semantic.lock`. CI runs `pip-audit` on both and fails on any known vulnerability that is not listed below.
- The base image is pinned by digest in the `Dockerfile`. Dependabot proposes updates for pip, npm, GitHub Actions and Docker weekly.
- Each production release gets a CycloneDX SBOM and the release manifest attached to its GitHub Release, and a build-provenance attestation of the manifest.
- Model and data files are hash-pinned in code. The public image contains no pickle files.

## Accepted known vulnerabilities

Each entry says why it is accepted and when to remove it. CI ignores exactly these IDs.

| Package | IDs | Why accepted | Remove when |
|---|---|---|---|
| orjson 3.13.0 | PYSEC-2026-4403, PYSEC-2026-4404, PYSEC-2026-4405, PYSEC-2026-4406 | No fixed release exists (checked 16 Dec 2026). `langgraph-sdk` requires orjson ≥ 3.11.5, so no older unaffected version can be installed. orjson is loaded in the public process through `langsmith`; LangSmith tracing is not configured, and the service parses requests with Pydantic and the standard library, not orjson. Exposure is therefore indirect, but not proven absent. | A fixed orjson release is available: Dependabot will propose it; then delete these IDs from `ci.yml` and this table |

## Owner settings outside the repository

Branch protection on `main`, secret scanning with push protection, and private vulnerability reporting are repository settings the owner enables on GitHub.
