# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/).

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
