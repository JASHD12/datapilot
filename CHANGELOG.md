# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Engineering foundation: ruff, mypy, pytest-cov, pre-commit, Makefile.
- CI matrix (Python 3.11/3.12), CodeQL, Dependabot, deploy and uptime workflows.
- Versioned serving API (`/v1`), model bundles with integrity hashes, PSI drift monitoring, Prometheus metrics, rate limiting, API-key auth.
- pandera data contracts on uploads; guarded read-only SQL layer (sqlglot + DuckDB).
- Multi-stage Docker image, Prometheus/Grafana/MLflow compose profiles.
- New React + Vite + TypeScript website (`web/`): recruiter-first home, four case studies with recorded results and limitations, live API playground with cold-start/offline handling, EN/DE, self-hosted fonts, Impressum/Datenschutz templates. The previous static app is served unchanged (minus the Google Fonts import) at `/workbench/`.
- Agent handover plan in `docs/HANDOVER_PLAN.md`.

## [0.4.0]
- Grounded generation study, retrieval study, review robustness study, Cloudflare Pages demo.
