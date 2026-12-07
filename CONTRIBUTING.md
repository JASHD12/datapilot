# Contributing

```bash
python -m venv .venv && source .venv/bin/activate
make install        # editable install with dev tools
make check          # ruff, mypy, pytest, artifact checks, browser tests
```

Rules that keep this project credible:

- Every published number must come from a recorded run (MLflow run id or a checked-in JSON artifact). Do not hand-edit metrics.
- Keep negative results. Add new evaluation periods rather than re-tuning on a test set.
- New packages (`serving/`, `agent/`, `dl/`) are type-checked strictly and formatted with `ruff format`.
- Never commit raw datasets, tokens or API keys. Olist data stays outside git.
