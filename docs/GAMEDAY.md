# Game days

A record of deliberate failure exercises. Each entry is something that was actually done, with what was observed. **No exercise has been recorded yet**; the template and the planned exercises are below.

## Template

```markdown
## YYYY-MM-DD · <short name>

- **Hypothesis:** what should happen
- **Setup:** where (local container, staging Space), which release_id
- **Action:** exactly what was broken and how
- **Observed:** what the visitor saw, what /v1/ops/summary, /metrics and traces showed, timings
- **Matched the hypothesis?** yes / no, and why
- **Follow-ups:** issues or changes, with links
```

## Planned exercises

| Exercise | How | Expected |
|---|---|---|
| Model API down | Staging with `DATAPILOT_LLM_BASE_URL` pointing at an unroutable host | Answers fall back to rules with `stage: budget, code: provider_unavailable`; breaker opens after 5 failures |
| Budget exhausted | `DATAPILOT_LLM_DAILY_CAP=1` on staging, ask two out-of-rules questions | Second falls back with `code: daily_cap` |
| Burst beyond capacity | 8 concurrent slow requests against a local container | Two run, four wait up to 5 s, the rest get 503; queue depth visible in `/v1/ops/summary` |
| Bad release | Publish a staging build whose `/ready` fails | Staging smoke fails; production never receives it |
| Production smoke failure | Manually fail the production smoke in a dry run on a fork | Promote job republishes `prod-current` and opens an issue |
| Retrieval models missing | Start a container without `DATAPILOT_RETRIEVAL_DIR` | Service starts with BM25; `/v1/analyst/version` says so; smoke against a rerank manifest fails loudly |
