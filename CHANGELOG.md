# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Engineering foundation: ruff, mypy, pytest-cov, pre-commit, Makefile.
- CI matrix (Python 3.11/3.12), CodeQL, Dependabot, deploy and uptime workflows.
- Versioned serving API (`/v1`), model bundles with integrity hashes, PSI drift monitoring, Prometheus metrics, rate limiting, API-key auth.
- pandera data contracts on uploads; guarded read-only SQL layer (sqlglot + DuckDB).
- Multi-stage Docker image, Prometheus/Grafana/MLflow compose profiles.
- Agent handover plan in `docs/HANDOVER_PLAN.md`.

## [0.4.0]
- Grounded generation study, retrieval study, review robustness study, Cloudflare Pages demo.
