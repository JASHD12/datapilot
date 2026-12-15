# Release status and next experiments

The [v0.6 analyst](ANALYST.md) ships a constrained planning graph, six study tools, a review simulator, cited retrieval, prediction endpoints, reproducible benchmarks and release checks. The [training study](PLANNER_MODEL.md) documents a real LoRA run and its limits. The public planner remains deterministic.

## Release verification

- Check the target commit in GitHub Actions. Verify both supported Python versions, the browser suite and the live Docker smoke check.
- Use the [release checklist](DEPLOYMENT.md) for a dedicated public Space. Verify the release digest and the queue, refusal and citation requests on the public host before pointing Pages at it.
- Compare future releases with the [paced warm run on CPU Basic](benchmarks/analyst-hosted.json). Measure wake time and cost separately. Keep the existing replays available.

## Next experiments

1. **Generalization of queues.** Obtain an untouched chronological period with per-row timestamps. Compare daily capacity, tied scores and workload variability. Choose rules on development periods and report uncertainty by time block.
2. **Planner errors.** Evaluate unseen prompt sources beyond the synthetic template families. Separate invalid serialization from incorrect intent or arguments. Require the candidate to exceed the rules under the same safety and resource constraints before changing the default.
3. **Evidence.** Add a fresh bilingual set that distinguishes complaints from resolutions. Test versioned definitions and explicit conflicting evidence. Preserve the current study and report how many accepted answers cite an actual relevant first passage.
4. **Reference monitoring.** Rebuild train-only feature distributions from the original archive. The exported snapshot lacks those distributions, so PSI stays unavailable until a compatible reference exists.

The [original v0.4 handover](archive/HANDOVER_PLAN-v0.4.md) is archived for project history. Its status claims and task list are obsolete.

