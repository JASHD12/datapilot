# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Changed
- The Evaluations route shows the rules-versus-hybrid planner comparison on the golden set and the promotion record. `evaluate_planner_hybrid.py` writes a site copy, `frontend/analyst-hybrid.json`, and `--check` keeps it in step.
- The project page lists the 0.7 features and links to the system design, runbook, service levels, decision records and security policy.
- README and CV link to the Space until the Pages deployment is switched on; the README gains a "New in 0.7" section and the golden-set result.
- Dependencies: `actions/checkout`, `actions/setup-node` and `actions/upload-artifact` v7, `docker/build-push-action` v7, `docker/setup-buildx-action` v4; `duckdb` up to 2.x, `pypdf` up to 7.x, `mypy` up to 2.x (follow-up intents are now typed for it), `sentencepiece` 0.2.3 for training. All checks pass with duckdb 2.0.1, pypdf 7.4.0 and mypy 2.5.0, and a new test covers PDF text extraction.
- Dependabot no longer proposes new Python minor versions for the base image: the lock targets 3.12, and 3.15 cannot build it.
- Actions: `actions/setup-python` v7, `actions/download-artifact` v8, `actions/attest-build-provenance` v4, `cloudflare/wrangler-action` v4.
- The training pins stay as recorded for the published planner run: torch 2.15, huggingface-hub 2.7, safetensors 0.8, cmake 4 and protobuf 7 were declined, and Dependabot now leaves `training/` alone.
- The `planner` extra stays on llama-cpp-python 0.3.16, the version of the recorded planner run that the training scripts check; Dependabot ignores it.

## [0.7.0] · Live users and operations

### Added
- Hybrid planner: rules first; a hosted model is asked only when the rules refuse or clarify, returns one JSON action (typed plan or one guarded `SELECT` over aggregate marts), and falls back to the rules on any failure. Off by default; `shadow` counts agreement; `on` needs a promotion record from a gate declared before scoring. Daily budgets, a circuit breaker and a proposal cache.
- Seven aggregate marts (`scripts/build_marts.py`, cells of at least 20 orders) and the guarded SQL tool; `/v1/analyst/schema`.
- Golden set of 167 questions (AI-assisted labels, frozen dev/test split), offline evaluator for rules-only, hybrid and LLM-only from recorded responses, and a nightly paced live evaluation.
- Refusal reasons (`decision {stage, code}`) with a break-it panel; follow-up questions from the previous plan; stage timings and per-request traces; two-minute tour; share links and Open Graph image; order scorer and batch CSV; opt-in feedback; Status route and `/v1/ops/summary`.
- Wake handling in the browser: saved replays while the Space starts, one automatic resend when it is ready, version-mismatch notice.
- Per-visitor rate limiting from the right-most proxy hop with a salted, never-stored key; admission queue; Content-Security-Policy and related headers on the app and the Pages build.
- Staged deploys with automatic rollback to `prod-current`, version tags and Releases with SBOM and provenance attestation; 15-minute status probes with history on the `status` branch; owner-run wake benchmark.
- v2 delivery experiment, declared before results: protocol, point-in-time features with leakage tests, training script, weekly monitoring replay, power analysis and online test design. No v2 results yet.
- Docs: system design, SLOs, threat model, runbook, game-day template, ADRs, security policy.

### Changed
- Base image pinned by digest; Dependabot covers Docker; CI adds a 90 % coverage gate on the analyst, serving and SQL-guard packages, `pip-audit` and an SBOM.
- `filelock` 4.2.10 → 4.3.3 for published advisories. `orjson` 3.13.0 advisories have no fix yet and are listed as accepted in `SECURITY.md`.
- README and CV link the always-on static site first.

## [0.6.0] · Delivery analyst

- Added six typed study tools, fixed DuckDB aggregations, a LangGraph plan validator, cited responses and a sample review simulator.
- Compared BM25, multilingual E5, fusion and reranking on the original seed set and external XQuAD data. Preserved v1 experiments.
- Trained and evaluated a Qwen LoRA planner against rules and the original model. Kept the stronger deterministic planner as the public default.
- Unified the public API and browser model exports, corrected synthetic labeling, scoped uploads and separated monitoring references.
- Added offline replays, automated evaluation, local HTTP timings, guarded packaging and live Linux container checks.

## [0.5.0] · Engineering foundation

### Added
- Engineering foundation: ruff, mypy, pytest-cov, pre-commit, Makefile.
- CI matrix (Python 3.11/3.12), CodeQL, Dependabot, deploy and uptime workflows.
- Versioned serving API (`/v1`), model bundles with integrity hashes, PSI drift monitoring, Prometheus metrics, rate limiting, API-key auth.
- pandera data contracts on uploads; guarded read-only SQL layer (sqlglot + DuckDB).
- Multi-stage Docker image, Prometheus/Grafana/MLflow compose profiles.
- Agent handover plan in `docs/archive/HANDOVER_PLAN-v0.4.md`.

## [0.4.0]
- Grounded generation study, retrieval study, review robustness study, Cloudflare Pages demo.
