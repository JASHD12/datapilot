# 1. Rules first, guarded model second

**Status:** accepted (v0.7). **Context:** a LoRA-tuned 0.5B planner matched 185 of 300 test plans; the rules matched 270. Visitors still ask questions the rules refuse.

**Decision.** Keep `rules-v1` as the fast path and the recorded baseline. Call a hosted model only when the rules refuse or clarify and the question clears the blocklist. The model returns exactly one JSON action; plans go through the same `Plan` validation, SQL through `sql_guard` on aggregate marts. Every failure falls back to the rule outcome. `on` mode needs a promotion record produced by an evaluation gate declared before scoring.

**Consequences.** The model can only add answers, never change one the rules give; the ceiling of improvement is the set of questions the rules stop on (see the reachability counts in `training/reports/hybrid-planner.json`). Rules-v1 gaps such as g119 stay until a new rules version is evaluated against the same golden set.
