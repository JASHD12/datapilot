.PHONY: install lint format typecheck test cov serve pipeline web-dev web-build docker check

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

pipeline:
	datapilot pipeline

web-dev:
	cd web && npm run dev

web-build:
	cd web && npm ci && npm run build

docker:
	docker build -t datapilot:local .

check: lint typecheck test
	$(PY) scripts/build_demo.py --check
	$(PY) scripts/build_public.py --check
	$(PY) scripts/build_browser_sample.py --check
	$(PY) scripts/check_research.py
	npm run test:browser
