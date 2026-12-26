# Usability dimension (P1, ticket #32)

**Requirement:** [#14 Usability](https://github.com/pkking/software-fitness/issues/14) (Epic [#1](https://github.com/pkking/software-fitness/issues/1) P1)
**Ticket:** [#32 Derive and validate usability principles and evaluators](https://github.com/pkking/software-fitness/issues/32)
**Branch:** `p1/usability` (held-out split: `heldout/p1-usability`, never merged)
**Framework reuse:** P0 artifact contracts, evaluator runtime/result contract, validation harness, governance/approval model, and portable consumption contract are reused; no separate framework was introduced.

## 1. Verified knowledge sources and licensing boundary

Bibliographic facts were verified against publisher catalogue/table-of-contents material and library/publisher records on 2026-12-26. Only public bibliographic facts, chapter/section titles as identifiers, and original paraphrases are stored here. No source body text, code listing, figure, table, or excerpt is reproduced, and no artifact carries a `quote` field (same boundary as #17).

| Role | Work | Edition / publisher / year | ISBN-13 | Verified sections used |
|---|---|---|---|---|
| Primary | *Don't Make Me Think, Revisited: A Common Sense Approach to Web Usability*, Steve Krug | 3rd edition, New Riders (Pearson Education), 2014 (copyright 2014), 216 pp. | 978-0-321-96551-6 (print; ISBN-10 0-321-96551-5) | Ch. 1 "Don't make me think!" / "Krug's First Law of Usability", p. 10 (verified); Ch. 4 "Animal, Vegetable, or Mineral?" / "Why users like mindless choices", p. 42 (verified); Ch. 9 "Usability testing on 10 cents a day" / "Several True Things About Testing", section page unverified |
| Supporting | *The Design of Everyday Things: Revised and Expanded Edition*, Don Norman | Revised and Expanded edition, Basic Books, 2013 (copyright 2013), 368 pp. | 978-0-465-05065-9 | Ch. 4 "Knowing What to Do: Constraints, Discoverability, and Feedback" / "Applying Affordances, Signifiers, and Constraints to Everyday Objects" (chapter range pp. 123-161 verified; section page unverified) |

Verification provenance: publisher sample/table-of-contents PDFs and product pages for the named editions (Pearson/Peachpit and sensible.com TOC for Krug; Basic Books/Hachette and author site section headings for Norman), plus library catalogue records for ISBN/edition confirmation. Page numbers are recorded only where verified; edition is part of citation identity. Where a section page could not be verified, `page` is `null`, `page_verification` is `unverified`, and `source_ref` says `page unverified` rather than inventing a page. See `docs/ATTRIBUTION.md`.

## 2. Principles and derived criteria (v0.1.0)

All three criteria are `status: approved`, `version: 0.1.0`, attributed to the project (`authority.attribution: project`, `level: advisory`), with the source-grounded principle embedded in `principle.provenance`. Thresholds are project-chosen, not source-stated numbers, and carry `change_control: approval-required`.

| Criterion ID | Direction | Source ref (identifier only) | Derived project rule | Project thresholds |
|---|---|---|---|---|
| `criterion.usability.cognitive-load.concise-cli-output` | usability-cognitive-load | Don't Make Me Think, Revisited (3rd ed.), Ch. 1 "Don't make me think!" / "Krug's First Law of Usability", p. 10 | In-scope CLI modules keep static user-facing output concise: each static message is within the line limit, no block has more consecutive output calls than the limit, and no message contains a decorative separator/banner line. | `max_lines_per_message = 1`; `max_consecutive_output_calls = 3` |
| `criterion.usability.discoverability.self-explaining-cli` | usability-discoverability-feedback | The Design of Everyday Things (Revised and Expanded ed.), Ch. 4 "Knowing What to Do: Constraints, Discoverability, and Feedback" / "Applying Affordances, Signifiers, and Constraints to Everyday Objects", page unverified | In-scope argparse CLI modules declare a non-empty usage description or epilog, give every `add_argument` call non-empty help text, and contain no exception handler that silently swallows failures. | `min_help_text_chars = 1`; `max_silent_exception_handlers = 0` |
| `criterion.usability.task-validation.representative-user-task` | usability-task-validation | Don't Make Me Think, Revisited (3rd ed.), Ch. 9 "Usability testing on 10 cents a day" / "Several True Things About Testing", page unverified | A CLI/tooling usability claim is supported by a documented representative user-task scenario on a pinned revision recording task success, completion time/steps, errors, effort, and human-versus-proxy provenance; the automated evaluator never assigns passed/failed from code alone. | `min_representative_tasks = 1`; `min_proxy_repeat_runs = 3` |

Each criterion artifact defines compliance, violation, insufficient-evidence, non-applicability, representative ambiguous cases, observable evidence, applicability, exceptions, limitations, and approval-required thresholds. See `framework/criteria/<id>/0.1.0.json`.

## 3. Evaluators and fixtures

| Evaluator ID | Kind | Runtime implementation | Fixtures |
|---|---|---|---|
| `evaluator.usability.cognitive-load.concise-cli-output.ast` | deterministic | `framework/runtime/evaluators/usability.py` | compliant / violating / ambiguous under `framework/evaluators/fixtures/` |
| `evaluator.usability.discoverability.self-explaining-cli.ast` | deterministic | `framework/runtime/evaluators/usability.py` | compliant / violating / ambiguous |
| `evaluator.usability.task-validation.representative-user-task.unsupported` | deterministic (context-required routing) | `framework/runtime/evaluators/usability.py` | compliant / violating / ambiguous / no-cli |

All evaluators follow `software-fitness-evaluator-result/1.0`, pin criterion and evaluator content hashes, emit concrete evidence and explicit limitations, and are deterministic/repeatable. Shared CLI analysis helpers live in `framework/runtime/evaluators/cli_analysis.py`.

- **Cognitive-load evaluator** locates CLI modules (`argparse`/`click`/`typer` imports, parser construction, or a `__main__` guard) and inspects static `print` / `sys.stdout`/`sys.stderr.write` calls. Consecutive output-call runs above 3, static messages above 1 line, or decorative separator/banner lines are violations. A CLI module with no visible output that delegates to an imported helper is `not-evaluated`; no CLI modules is `not-applicable`.
- **Discoverability/feedback evaluator** inspects argparse `ArgumentParser` description/epilog metadata, every `add_argument` help text (resolving module-level string constants), and silent exception handlers (`pass`, `...`, bare `return`/`continue`). Missing/empty description or help, or a silent handler, is a violation. Parser factories, click/typer metadata, dynamic help strings, or partial parse failures route to `not-evaluated`; no CLI modules is `not-applicable`.
- **Task-validation evaluator** is context-required and never emits `passed` or `failed`. For CLI modules it returns `not-evaluated` with `unsupported: true` and lists scenario-like function names if present; with no CLI modules it returns `not-applicable`; non-Python targets return `unavailable`.

## 4. Empirical task scenario (requirement #14)

### Scenario and harness

Harness: `docs/usability/measure_task_scenario.py`; recorded result: `usability/task-scenario.json` (`software-fitness-usability-scenario/1.0`). Representative user task for this repository's CLI/tooling:

1. **discover** applicable criteria and approved evaluators;
2. **evaluate** a pinned revision (`f301c527fcc214e8f9ce25bb219cdba5ae067435cb65d0d96f16cc0b6e299fc4`);
3. **retrieve** traceable results/evidence;
4. **handle a structured error** (request an out-of-scope target).

The harness runs two workflows on the same pinned revision and target tree: the **baseline** direct `fitness.py` CLI without a single JSON contract (six separate evaluator runs plus manual extraction code, plain-text error output), and the **candidate** portable JSON-in/JSON-out contract (`portable.py` discover/evaluate/retrieve with structured error payloads). One warm-up run and 5 measured repeats per workflow were executed; each measured run records task success, completion time (wall clock including Python startup), step count, errors, and command characters as an effort proxy.

### Results (5 measured repeats)

| Workflow | Task success | Steps | Errors | Command chars | Total time median (s) | Total time range (s) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline direct `fitness.py` CLI | 0/4 tasks per run (0.0 success rate; structured-error task always fails) | 9 | 1 | 2908 | 1.205 | 1.198–1.211 |
| Candidate portable JSON contract | 4/4 tasks per run (1.0 success rate) | 4 | 0 | 959 | 1.061 | 1.059–1.072 |

Per-task detail (median seconds, candidate / baseline):

| Task | Candidate success | Baseline success | Candidate time | Baseline time |
|---|---:|---:|---:|---:|
| discover | 5/5 | 5/5 | 0.042 | 0.042 |
| evaluate | 5/5 | 5/5 | 0.910 | 1.106 |
| retrieve | 5/5 | 5/5 | 0.042 | 0.015 |
| structured_error | 5/5 | 0/5 | 0.065 | 0.042 |

Interpretation: the portable contract reduces the workflow from 9 steps to 4, cuts command characters from 2908 to 959 (~67% lower), removes the structured-error failure, and slightly reduces total wall time (median 1.205 s -> 1.061 s, 0.144 s lower, spread ~0.013 s on both sides). Baseline retrieval is faster in raw seconds because it only reads six small JSON files, but it requires the user to write/run extraction code and cannot retrieve provenance-rich results through a supported contract. The baseline discover command lists all manifest versions, while the portable contract returns the approved baseline configuration. No task was worse in success, steps, or errors.

### Limitations of the empirical scenario (explicit)

- **No human participants were involved.** This is an agent-scripted walkthrough executed by the AFK agent, not observation of intended users; it is a proxy for CLI mechanics and structured feedback.
- **What a human study would add:** real-user comprehension of help/error text, learnability over repeated use, error recovery, accessibility with assistive technology, satisfaction, and validation that the chosen tasks represent actual maintainer/developer goals.
- Completion time is single-machine wall clock including Python process startup and is environment-dependent; it is not a universal performance claim.
- Effort is approximated by step count and command characters, not measured mental effort.
- The baseline is the direct `fitness.py` CLI without the portable contract, and the candidate is the already-approved P0 portable contract; this ticket measures an existing usability difference and does not merge a new code change.
- Reproduce with:

```bash
python3 docs/usability/measure_task_scenario.py \
  --repeats 5 --warmups 1 --out usability/task-scenario.json
```

## 5. Independent evaluator validation evidence

- **Config:** `framework/validation/config.p1.usability.json` (`validation.config.p1.usability@0.1.0`), three criteria/evaluators, 24 public cases, held-out manifest pinned by hash.
- **Public cases:** 24 new usability cases (8 per criterion: 2 compliant, 2 violating, 2 ambiguous, 2 out-of-scope) under `framework/validation/cases/<criterion>/0.1.0.json`; existing public cases unchanged.
- **Held-out cases:** 12 new usability cases (4 per criterion: 1 each category) on branch `heldout/p1-usability` (never merged), manifest `heldout.p1.usability@0.1.0` content hash `sha256:15d22f6f7fc66af9d9694568839d2c2d3e2feb90c91c621d507bc129721702ff` pinned in the config. Missing or mismatched held-out data reports `unavailable`, never a pass.
- **Report:** `framework/validation/reports/report.p1.usability/0.1.0.json` (`status: completed`, `all_required_passed: true`):
  - public: 24 cases, agreement 1.0, FP 0, FN 0, unknown outcomes 13 (expected not-evaluated/unavailable), repeatability 1.0;
  - held-out: 12 cases, agreement 1.0, FP 0, FN 0, unknown 6, repeatability 1.0;
  - overall: 36 cases, agreement 1.0, FP 0, FN 0, repeatability 1.0.
- **Fixtures:** compliant/violating/ambiguous fixtures for all three evaluators plus a no-cli fixture for task validation under `framework/evaluators/fixtures/<evaluator-id>/`.
- **Tests:** `framework/tests/test_usability.py` covers criteria, evaluators, fixtures, public cases, held-out hash pinning, empirical scenario, and governance.
- **Governance:** `framework/approvals/approval.p1.usability/0.1.0.json` (approver `pkking`, maintainer, non-author) pins the criteria, evaluator manifests, public case sets, validation config, and validation report hashes; review ref `pkking/software-fitness#32`.

Reproduce validation with a held-out checkout:

```bash
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1.usability.json \
  --heldout-dir <heldout-p1-usability-checkout>/framework/validation/heldout \
  --format text
```

## 6. Project self-assessment (baseline findings on this repository)

Running the three new evaluators on this branch working tree (pinned revision HEAD) yields honest baseline findings, not a universal usability score:

- `evaluator.usability.cognitive-load.concise-cli-output.ast`: **failed** (violation) — `framework/tools/fitness.py:86` and `:90` contain two-line static messages and `framework/tools/verify_candidate.py:36-39` has 4 consecutive user-facing output calls above the limit of 3.
- `evaluator.usability.discoverability.self-explaining-cli.ast`: **failed** (violation) — e.g. `docs/performance/measure_workload.py` has an argparse parser with no description and 13 arguments without help text; `framework/tools/verify_candidate.py` has 17 arguments without help text; `framework/tools/check_protection.py` has one silent exception handler. `docs/usability/measure_task_scenario.py` and `framework/tools/validate_evaluators.py` pass their CLI metadata checks.
- `evaluator.usability.task-validation.representative-user-task.unsupported`: **not-evaluated** (`unsupported: true`) — ten CLI modules located; automated task-validation verdict is withheld by design, while this ticket's scripted scenario provides proxy evidence in section 4.

These findings identify concrete follow-up opportunities (CLI help text, concise output, silent failure handling) without synthesizing an aggregate score or overriding correctness/security gates.

## 7. Declared unsupported / non-applicable principles

**Declared unsupported for automated verdict:**

- **Representative user-task validation** requires intended-user context, task representativeness, participant provenance, and honest measurement reporting; the evaluator only routes to `not-evaluated` and never auto-passes or auto-fails.
- **Semantic quality of help and error text** (whether wording is clear, accurate, or actionable) is not judged by the deterministic AST rubric; only presence of metadata and absence of silent handlers are checked.
- **click/typer and hand-rolled CLI metadata** are not inspected by the reference implementation and route to `not-evaluated`.
- **Human factors outcomes** such as comprehension, learnability, satisfaction, accessibility with assistive technology, and mental effort are not measured by the scripted scenario; a human study is required.

**Declared non-applicable to this project's text CLI/tooling context:**

- Krug's visual design, typography, colour, layout, billboard scanning, graphical navigation/breadcrumbs, and mobile/touch guidance are non-applicable to a text CLI surface in this iteration.
- Norman's physical affordances, signifiers, constraints, mappings, and graphical feedback examples are non-applicable to a text CLI; only the textual discoverability/feedback principle is adapted, with the GUI-only aspects explicitly excluded.
- Library-only targets with no CLI entry point are `not-applicable` for all three criteria.

**Known limitations:**

- The reference evaluators support Python source files only; non-Python targets return `unavailable` with `unsupported: true`.
- Static output structure and argparse metadata are proxies for usability and can produce false positives/negatives (for example intentional multi-line structured output or help text supplied dynamically).
- Agreement on finite hand-authored cases is not semantic equivalence; the labeler had repository access including evaluator implementations, so strict blind labeling was not possible.
- Held-out protection is branch separation plus hash pinning, not access control; GitHub collaborators can read all branches.
- Thresholds are project-chosen initial proposals and remain `change_control: approval-required`.
- No aggregate fitness score is synthesized; mandatory correctness, safety, security, reliability, and cross-dimensional gates remain in force.
