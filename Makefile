.PHONY: install lint format typecheck test cov serve serve-api web-dev web-build docker check

PY ?= python

install:
	$(PY) -m pip install -e '.[dev]'

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

typecheck:
	mypy

test:
	$(PY) -m pytest -q

cov:
	$(PY) -m pytest -q --cov --cov-report=term-missing

serve:
	datapilot serve

serve-api:
	datapilot serve-api --host 127.0.0.1

web-dev:
	$(PY) -m http.server 5173 --bind 127.0.0.1 --directory frontend

web-build:
	$(PY) scripts/build_public.py --check
	$(PY) scripts/package_release.py web --out dist --api-url "$$ANALYST_API_URL"

docker:
	docker build -t datapilot:local .

check: lint typecheck test
	$(PY) scripts/check_links.py
	$(PY) scripts/build_demo.py --check
	$(PY) scripts/build_public.py --check
	$(PY) scripts/build_browser_sample.py --check
	$(PY) scripts/build_front_page.py --check
	$(PY) scripts/build_planner_errors.py --check
	$(PY) scripts/build_rule_study.py --check
	$(PY) scripts/build_ledger.py --check
	$(PY) scripts/record_demos.py --check
	$(PY) scripts/stamp_assets.py --check
	$(PY) scripts/check_research.py
	$(PY) scripts/evaluate_analyst.py --check
	$(PY) scripts/evaluate_suggestions.py --check
	$(PY) scripts/evaluate_planner_hybrid.py --check
	$(PY) scripts/power_analysis.py --check
	$(PY) scripts/train_planner.py verify
	npm run lint
	npm run typecheck
	npm run test:browser
	node scripts/check_snippets.mjs
