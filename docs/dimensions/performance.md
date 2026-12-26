# Performance efficiency dimension (P1, ticket #28)

This document records the traceable performance-efficiency principles,
criteria, evaluators, validation evidence, empirical baseline/candidate
measurements, limitations, and declared unsupported or non-applicable items for
the P1 performance dimension. It reuses the P0 framework contracts, runtime,
validation harness, held-out branch protection, and approval governance; no
separate framework is introduced.

## 1. Sources and licensing boundary

Authorized source direction: #10 (P1 performance efficiency), under the #17
paraphrase-only licensing boundary.

| Role | Work | Edition / bibliographic facts (verified) | Verification |
|---|---|---|---|
| Primary | *Systems Performance: Enterprise and the Cloud* — Brendan Gregg | 2nd edition, Addison-Wesley (Pearson Education), 2021 (copyright 2021; published December 2020), ISBN-13 978-0-13-682015-4, ISBN-10 0-13-682015-8 | Publisher sample TOC (`9780136820154_Sample.pdf`) for edition, copyright, ISBN, chapter/section headings and page numbers; author/publisher book pages |
| Supporting | *Computer Systems: A Programmer's Perspective* — Randal E. Bryant and David R. O'Hallaron | 3rd edition, Pearson, published 2015 (copyright 2016), ISBN-13 978-0-13-409266-9, ISBN-10 0-13-409266-X | CMU CS:APP 3e author site and publisher/catalog records |

Boundary applied:

- Only public bibliographic facts, chapter/section titles as bibliographic
  identifiers, and **original paraphrases** appear in this repository. No book
  body text, code listings, figures, tables, or excerpts are reproduced; there
  is no `quote` field.
- `source_ref` uses the verified edition, chapter/section heading, and page
  from the publisher table of contents. Section titles are identifiers only.
- CS:APP is a verified supporting source for hardware/software interaction and
  locality context. It is **not** used to manufacture an automated criterion:
  cache/microarchitectural locality is declared unsupported for automated
  verdict from repository evidence in this iteration (see section 7).

## 2. Principles, criteria, and evaluators (v0.1.0)

All three criteria are `status: approved` v0.1.0 under
`framework/approvals/approval.p1.performance/0.1.0.json`; thresholds are
`change_control: approval-required` project choices, not source-stated numbers.

| Criterion ID | Direction | Source (2nd ed.) | Derived rule (summary) | Evaluator ID (kind) |
|---|---|---|---|---|
| `criterion.performance.measurement.reproducible-baseline` | measurement-driven-analysis | Ch. 2 "Methodologies" / "2.5.6 Scientific Method", p. 44 (related 2.5.16 p. 59, 2.8.1 p. 73, 12.3.9 p. 665) | A comparative performance claim must name baseline and candidate revisions, match hardware/config/workload/warm-up conditions, report at least 3 repeats per side with sample-consistent variability within the spread limit, and account for measurement overhead. | `evaluator.performance.measurement.reproducible-baseline.record` (deterministic) |
| `criterion.performance.bottleneck.resource-constraint` | bottleneck-identification | Ch. 2 "Methodologies" / "2.5.9 The USE Method", p. 47 (related 2.3.11 p. 33, 2.3.12 p. 34, 2.5.12 p. 55, 2.5.13 p. 56) | An improvement claim must name a bottleneck/resource constraint with quantitative evidence, link the change to relieving it and moving the user-visible metric, report trade-offs, and record passing correctness/reliability checks. | `evaluator.performance.bottleneck.resource-constraint.rubric` (semantic, deterministic reference rubric) |
| `criterion.performance.efficiency.unit-resource-cost` | resource-efficiency | Ch. 2 "Methodologies" / "2.5.11 Workload Characterization", p. 54 (related 2.3.10 p. 32, 2.3.11 p. 33, 2.3.12 p. 34, 1.6 p. 6) | An efficiency claim must report a user-visible primary metric (latency, throughput, or unit-resource cost) with positive workload units and a resource constraint; proxy metrics are labeled diagnostic and cannot be the sole basis. | `evaluator.performance.efficiency.unit-resource-cost.record` (deterministic) |

### Measurement record contract (`software-fitness-performance-record/1.0`)

All three evaluators read one language-neutral JSON record at
`performance/measurements.json` in the pinned target tree. Required blocks:

- `subject`: workload name/units, `user_visible_metric` (`name`, `kind:
  user-visible`, `unit`, direction), `resource_constraint`.
- `conditions`: equal `baseline`/`candidate` hardware, config, workload, and
  `warmup_runs`.
- `measurements`: per-side numeric sample lists keyed by primary metric name.
- `variability`: per-side `min`/`max`/`median` consistent with the samples.
- `measurement_overhead`: estimation method and numeric estimated overhead.
- `proxy_metrics`: optional list, each labeled `kind: proxy` with a diagnostic
  note.
- `bottleneck`: resource, quantitative evidence items, `addressed_by`,
  `user_visible_metric`.
- `trade_offs`, `correctness.checks` with boolean outcomes.
- `claim`: type, baseline/candidate revisions, metric, summary.

No record -> `not-applicable` (no performance claim). Malformed record, missing
claim type, qualitative-only bottleneck, unknown correctness outcome, or
variability above the spread limit -> `not-evaluated`; no verdict is forced.
Out-of-scope cases never pass or fail.

## 3. Empirical baseline/candidate work

### Representative workload and resource constraint

- **Workload:** `python3 framework/tools/fitness.py run --all --target
  framework --revision main` over a fixed extracted target tree
  (`framework/` from `main` commit `2d609c4`, tree hash
  `sha256:2234e9144ae13d7163bbd7c458b029f97faff6ebb3af608b234c6f610eb75e59`),
  evaluating 6 P0 evaluators (6 evaluation units per invocation).
- **Comparable conditions:** one process at a time, same hardware/OS/Python,
  same target tree, same revision, one warm-up run per side, 7 interleaved
  measured repeats per side.
- **User-visible metric:** CLI wall-clock latency per invocation
  (`wall_latency_ms`, lower-is-better); derived throughput (evaluations/s) and
  unit-resource cost (child CPU seconds per evaluation).
- **Proxy metrics (diagnostic only, not user-visible):** `cProfile` cumulative
  time and call count for `duplication.normalized_stmt_shape` and total function
  calls. These locate the bottleneck but do not replace the CLI latency metric.
- **Measurement overhead:** per-sample `perf_counter` + `getrusage`
  instrumentation measured at ~0.00035 ms/sample; control `python3 -c pass`
  process startup median ~8.9 ms, reported so process-launch cost is not
  mistaken for evaluator work.

### Identified bottleneck

Profiling the baseline on the fixed target showed the workload is CPU-bound in
the duplication evaluator: `normalized_stmt_shape` consumed 3.305 s cProfile
cumulative time across 6,602 calls (15,288,063 total function calls; profiled
total 4.585 s). The evaluator normalized the same statement nodes repeatedly
across overlapping long/short windows, paying `deepcopy` + AST transform +
`ast.dump` each time.

### Candidate change (unmerged, protected path)

- **Branch:** `candidate/p1-performance-duplication-shape` (never merged; based
  on `main`).
- **Commit:** `52a0778d3e08c25943faef4f37cf3ec6a5f960b975bfe1e0af76eb9e9f09e7ed`.
- **Change:** cache `normalized_stmt_shape` per AST statement node during one
  duplication evaluation pass (one small helper and cache threaded through the
  window helpers in `framework/runtime/evaluators/duplication.py`). Because the
  candidate is a protected runtime path, adoption requires a separate non-author
  maintainer approval record and validation report; it is empirical evidence
  here, not silently merged.

### Results (record: `performance/measurements.json`)

| Metric | Baseline (main `2d609c4`) | Candidate (`52a0778`) | Change |
|---|---:|---:|---:|
| Wall latency median (ms) | 1379.8 | 694.7 | 1.99x faster, 49.7% lower |
| Wall latency min–max (ms) | 1375.2–1394.4 | 686.2–710.3 | spread 19.1 vs 24.2 ms |
| Wall relative spread | 0.0139 | 0.0348 | both within 0.25 limit |
| Throughput (evaluations/s) | 4.35 | 8.64 | 1.99x |
| Unit-resource cost (child CPU s/eval) | 0.2293 | 0.1154 | 1.99x lower |
| cProfile `normalized_stmt_shape` cumtime (proxy, s) | 3.305 | 0.762 | 4.34x lower |
| cProfile total function calls (proxy) | 15,288,063 | 6,819,877 | 2.24x fewer |
| Baseline/candidate evaluator stdout | identical SHA-256 | identical SHA-256 | parity preserved |

**Trade-offs:** one in-memory cache entry per statement node for the duration
of a duplication evaluation pass, plus a small helper and an extra parameter
through the window helpers. No output, finding, or evidence changed.

**Correctness/reliability protected:** candidate stdout is byte-identical to
baseline; candidate passed the 84 P0 unit tests, `validate.py`,
`content_hash.py check`, and the P0 validation harness with held-out checkout
(public 52 + held-out 24, agreement 1.0). P0 gates, criteria, thresholds, and
held-out protection were not modified.

Reproduce the measurement:

```bash
python3 docs/performance/measure_workload.py \
  --baseline-root /tmp/wf-baseline-perf \
  --candidate-root /tmp/wf-candidate-28 \
  --target /tmp/wf-perf-target/framework --revision main \
  --baseline-revision 2d609c4ab7a8a69b0a8aa3ba322b6753cf938c88f07ba69cb8419284d50f474c \
  --candidate-revision 52a0778d3e08c25943faef4f37cf3ec6a5f960b975bfe1e0af76eb9e9f09e7ed \
  --repeats 7 --warmups 1 --workload-units 6 \
  --out performance/measurements.json
```

## 4. Evaluator validation evidence

- **Config:** `framework/validation/config.p1.performance.json`
  (`validation.config.p1.performance@0.1.0`), all 9 active criteria/evaluators,
  76 public cases, held-out manifest pinned by hash.
- **Public cases:** 24 new performance cases (8 per criterion, covering
  compliant, violating, ambiguous, and out-of-scope) under
  `framework/validation/cases/<criterion>/0.1.0.json`; existing 52 P0 public
  cases unchanged.
- **Held-out cases:** 12 new performance cases (4 per criterion) on branch
  `heldout/p1-performance` (never merged), plus the 24 P0 held-out cases =
  36 held-out cases; manifest `heldout.p1.performance@0.1.0` content hash
  `sha256:91eb4377a04863cbab35d0f1d7707ac8452ea4402d826170092f0f01c256d5a2`
  pinned in the config. Missing or mismatched held-out data -> `unavailable`,
  never a pass.
- **Report:** `framework/validation/reports/report.p1.performance/0.1.0.json`
  (`status: completed`, `all_required_passed: true`):
  - public: 76 cases, agreement 1.0, FP 0, FN 0, unknown outcomes 26 (expected
    not-evaluated/not-applicable), repeatability 1.0;
  - held-out: 36 cases, agreement 1.0, FP 0, FN 0, unknown 12, repeatability
    1.0;
  - overall: 112 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0.
- **Fixtures:** compliant/violating/ambiguous fixtures for all three evaluators
  under `framework/evaluators/fixtures/<evaluator-id>/`.
- **Tests:** `framework/tests/test_performance_dimension.py` covers criteria,
  evaluators, fixtures, case validation, held-out hash pinning, empirical
  record, and measurement-script behavior.

## 5. Project assessment (self-application)

Running the three performance evaluators on this repository at the pinned
revision (with `performance/measurements.json` present) returns `passed` for
all three criteria: the empirical record is a reproducible baseline comparison,
anchored in a quantified bottleneck with passing correctness checks and
trade-offs, and reports user-visible wall latency with workload units while
labeling proxy metrics. This is a self-assessment of the measurement evidence,
not a universal performance score.

## 6. Limitations

- The measurement record schema is a project convention; external benchmark
  suites need an adapter to supply equivalent evidence.
- Agreement on finite hand-authored cases is not semantic equivalence; the
  labeler had repository access including evaluator implementations, so strict
  blind labeling was not possible.
- Held-out protection is branch separation plus hash pinning, not access
  control: GitHub collaborators can read all branches.
- Bottleneck attribution from one record is correlational; stronger causality
  needs controlled experiments or richer profiling evidence.
- The empirical candidate is unmerged and touches a protected path; it needs
  independent maintainer approval and validation before adoption.
- The CLI workload measures wall and child CPU time; memory, I/O, and energy
  cost are not captured unless explicitly recorded.
- Thresholds (3 repeats, 0.25 relative spread) are project-chosen initial
  proposals, not source-stated numbers, and require approval to change.

## 7. Declared unsupported or non-applicable items

- **Hardware/software microarchitectural interaction (CS:APP supporting
  direction):** cache hierarchy, locality, instruction-level effects, and
  cycle-level counters are not reliably operationalizable from repository
  evidence or the measurement-record convention alone. No automatic verdict is
  manufactured; such analysis remains manual/diagnostic unless a future
  criterion and validated evaluator supply hardware-counter evidence.
- **Distributed/cloud queueing and capacity models:** out of scope for this
  single-process CLI dimension; no queueing or universal scalability claim is
  made.
- **Universal numeric performance targets or aggregate scores:** not
  prescribed; only project-chosen thresholds under approval-required change
  control and explicit per-criterion statuses are reported.
- **Non-performance targets or revisions with no performance claim:** declared
  `not-applicable`, not passed.
- **Exploratory profiles without a comparative claim:** declared
  `not-applicable` by criterion exception; not treated as validated evidence.
