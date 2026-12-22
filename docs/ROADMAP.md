# Release status and next experiments

**v0.10** adds a typed API with code snippets, a read-only MCP endpoint, a planner error explorer, a language model's answers with and without evidence, and a capacity test of the container. **v0.9** added a page of live demos (break-it run, SQL over the study tables, search inspector), uncertainty in the simulator and closest supported questions after a refusal. **v0.8** added a first screen with four role paths, live proof on the status page, a stricter SQL guard and browser code in small, checked modules.

**v0.7** adds the guarded hybrid planner (off until a recorded gate passes), aggregate marts with guarded SQL, refusal reasons, follow-ups, a tour, share links, an order scorer, opt-in feedback, a status page, per-visitor rate limits, security headers, staged deploys with automatic rollback and supply-chain checks. The declared v2 delivery experiment and its tooling are in place; its results wait for a run on the pinned archive. The React rebuild that was started on a side branch is retired ([ADR 4](adr/0004-keep-the-plain-javascript-frontend.md)).

The [v0.6 analyst](ANALYST.md) ships a constrained planning graph, six study tools, a review simulator, cited retrieval, prediction endpoints, reproducible benchmarks and release checks. The [training study](PLANNER_MODEL.md) documents a real LoRA run and its limits. The public planner remains deterministic.

The current plan is [HANDOVER_PLAN-2026-12.md](HANDOVER_PLAN-2026-12.md): a first screen by role, live demos, and access for a visitor's own tools. Open work and its order are in [TASKS.md](TASKS.md); the owner's decisions behind them are in [DECISIONS.md](DECISIONS.md).

## Release verification

- Check the target commit in GitHub Actions. Verify both supported Python versions, the browser suite and the live Docker smoke check.
- Use the [release checklist](DEPLOYMENT.md) for a dedicated public Space. Verify the release digest and the queue, refusal and citation requests on the public host before pointing Pages at it.
- Compare future releases with the [paced warm run on CPU Basic](benchmarks/analyst-hosted.json). Measure wake time and cost separately. Keep the existing replays available.

## Next experiments

1. **Generalization of queues.** Obtain an untouched chronological period with per-row timestamps. Compare daily capacity, tied scores and workload variability. Choose rules on development periods and report uncertainty by time block.
2. **Planner errors.** Evaluate unseen prompt sources beyond the synthetic template families. Separate invalid serialization from incorrect intent or arguments. Require the candidate to exceed the rules under the same safety and resource constraints before changing the default.
3. **Evidence.** Add a fresh bilingual set that distinguishes complaints from resolutions. Test versioned definitions and explicit conflicting evidence. Preserve the current study and report how many accepted answers cite an actual relevant first passage.
4. **Reference monitoring.** `scripts/build_monitoring_replay.py` computes train-only histograms and a weekly holdout replay; shipping a reference with the served model still needs a re-export with a new hash pin.
5. **Hybrid planner.** Record at least two candidate models on the golden set, score them against the declared gate, and publish the result either way. A rules-v2 that hands broad "late by X" questions to the mart stage would raise the reachable ceiling; it must be evaluated as a new version.
6. **Open engineering work.** A first recorded game day, and a cheaper evidence search: it takes most of the CPU time under load. Streaming answers and more tracing are not planned ([decision of 2026-12-17](DECISIONS.md)).

The [original v0.4 handover](archive/HANDOVER_PLAN-v0.4.md) is archived for project history. Its status claims and task list are obsolete.

