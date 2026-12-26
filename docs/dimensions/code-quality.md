# Code-quality dimension (P1, ticket #29)

**Requirement:** [#11 Code quality](https://github.com/pkking/software-fitness/issues/11) (Epic [#1](https://github.com/pkking/software-fitness/issues/1) P1)
**Ticket:** [#29 Derive and validate code quality principles and evaluators (P1)](https://github.com/pkking/software-fitness/issues/29)
**Branch:** `p1/code-quality` (held-out split: `heldout/p1-code-quality`, never merged)
**Framework reuse:** P0 artifact contracts, evaluator runtime/result contract, validation harness, governance/approval model, protection guard, and portability contract are reused; no separate framework was introduced.

## 1. Verified knowledge sources and licensing boundary

Bibliographic facts were re-verified against publisher/library catalogue and table-of-contents material on 2026-12-26. Only public bibliographic facts, chapter/section titles as identifiers, and original paraphrases are stored here. No source body text, code listing, figure, table, or excerpt is reproduced, and no artifact carries a `quote` field (same boundary as #17).

| Role | Work | Edition / publisher / year | ISBN-13 | Verified sections used |
|---|---|---|---|---|
| Primary (cited) | *Clean Code: A Handbook of Agile Software Craftsmanship*, Robert C. Martin | 1st edition, Prentice Hall (Pearson Education), 2008 (copyright 2009); publisher 464 pp., library records xxix + 431 numbered pp. | 978-0-13-235088-4 (ISBN-10 0-13-235088-2) | Ch. 7 "Error Handling" / "Use Exceptions Rather Than Return Codes", p. 104; related "Don't Return Null", p. 110; "Don't Pass Null", p. 111. Ch. 10 "Classes" / "Classes Should Be Small!", p. 136; related "Cohesion", p. 140; "Organizing for Change", p. 147. Ch. 1 "Clean Code" / "The Boy Scout Rule", p. 14. |
| Supporting (verified, not cited in criteria v0.1.0) | *Code Complete: A Practical Handbook of Software Construction*, Steve McConnell | 2nd edition, Microsoft Press, 2004-06-09; publisher 960 pp., library records xxxvii + 914 numbered pp. | 978-0-7356-1967-8 (ISBN-10 0-7356-1967-0; LCCN 2004049981) | Not cited in any v0.1.0 criterion. Facts verified so a future criterion may cite it only after selecting verified section/page locations. |

Verification provenance: Pearson/InformIT table-of-contents and sample-pages material for *Clean Code* 1st ed. (ISBN 978-0-13-235088-4), Open Library catalogue records, and Microsoft Press Store / WorldCat records for *Code Complete* 2nd ed. Page numbers are recorded only where verified; edition is part of citation identity. The P0 source was authorized in #17; #29 performs the P1 re-verification and derivation. See `docs/ATTRIBUTION.md`.

## 2. Principles and derived criteria (v0.1.0)

All three criteria are `status: approved`, `version: 0.1.0`, attributed to the project (`authority.attribution: project`, `level: advisory`), with the source-grounded principle embedded in `principle.provenance`. Thresholds are project-chosen, not source-stated numbers, and carry `change_control: approval-required`.

| Criterion ID | Direction | Source ref (identifier only) | Derived project rule | Project threshold(s) |
|---|---|---|---|---|
| `criterion.code-quality.error-handling.explicit` | error-handling | Clean Code (1st ed.), Ch. 7 / "Use Exceptions Rather Than Return Codes", p. 104 (related: "Don't Return Null", p. 110; "Don't Pass Null", p. 111) | In-scope error paths signal failures explicitly: functions raise exceptions or return documented explicit results instead of ambiguous error sentinels, and exception handlers do not silently swallow errors; caught errors are handled with context or re-raised unless an approved exception applies. | `max_silently_swallowed_exception_handlers = 0`; `max_ambiguous_sentinel_error_returns = 0` |
| `criterion.code-quality.classes.small-cohesive` | cohesion-responsibility | Clean Code (1st ed.), Ch. 10 / "Classes Should Be Small!", p. 136 (related: "Cohesion", p. 140; "Organizing for Change", p. 147) | Each in-scope class stays within the project's method-count and line limits, or carries an approved exception record; exceeding a limit is a candidate for splitting along responsibility boundaries. | `max_methods_per_class = 12`; `max_lines_per_class = 200` |
| `criterion.code-quality.boy-scout.improvement` | context-sensitive | Clean Code (1st ed.), Ch. 1 / "The Boy Scout Rule", p. 14 | No automatic pass/fail rule is manufactured. Evaluation locates in-scope files as candidates and defers compliance/violation judgment until a base revision and reviewer context are supplied; without that context the outcome is insufficient-evidence (not-evaluated). | `automated_boy_scout_disposition_without_context = "not-evaluated"` (policy) |

Each criterion artifact defines compliance, violation, insufficient-evidence, non-applicability, representative ambiguous cases, observable evidence, applicability, exceptions, limitations, and approval-required thresholds. See `framework/criteria/<id>/0.1.0.json`.

### Context-required declaration

`criterion.code-quality.boy-scout.improvement` is explicitly declared **not reliably operationalizable** (`operationalization.hint: context-required`, `reliably_operationalizable: false`, `why_not_operationalizable`, `required_context`). The rule is comparative: it relates a candidate revision to a base revision plus reviewer intent. No static pass/fail rule was invented for it.

## 3. Evaluators and fixtures

| Evaluator ID | Kind | Runtime implementation | Fixtures |
|---|---|---|---|
| `evaluator.code-quality.error-handling.explicit.rubric` | semantic | `framework/runtime/evaluators/error_handling.py` | compliant / violating / ambiguous under `framework/evaluators/fixtures/` |
| `evaluator.code-quality.classes.small-cohesive.ast` | deterministic | `framework/runtime/evaluators/classes_cohesion.py` | compliant / violating / ambiguous |
| `evaluator.code-quality.boy-scout.improvement.unsupported` | deterministic (locator + unsupported routing) | `framework/runtime/evaluators/boy_scout.py` | compliant / violating / ambiguous (all route to not-evaluated) |

All evaluators follow `software-fitness-evaluator-result/1.0`, pin criterion and evaluator content hashes, emit concrete evidence and explicit limitations, and are deterministic/repeatable.

- **Error-handling evaluator** is an evidence-based rubric over the Python AST. A handler is explicit when its own body raises, calls a handling/logging/reporting function, or returns an explicit translated error value; a handler whose body only passes/continues or returns a bare null-like value is a swallowed-exception violation candidate. Returns inside handlers are covered by the handler rule. A literal `-1` return, or a `None` return contradicting a non-optional annotation, is an ambiguous sentinel violation candidate; a `None` return with an `Optional`/`None` annotation is compliant; an unannotated `None` return is an insufficient-evidence candidate. Approved exception records supplied via `evaluator_config` cover handlers/functions (`exception.boundary-translation`, `exception.documented-optional-result`, `exception.best-effort-cleanup`).
- **Classes evaluator** reads `max_methods_per_class` and `max_lines_per_class` from the approved criterion (never hardcoded; missing thresholds yield `unavailable`), counts direct methods in each class body and the class line span, treats thresholds as inclusive upper bounds, and honors approved exception records keyed by `path::ClassName` (`exception.legacy-approved`, `exception.data-transfer-container`, `exception.framework-required`).
- **Boy-scout evaluator** only locates in-scope Python files as candidates, appends the criterion's `required_context` items to limitations, and **never** returns `passed` or `failed`. With in-scope files present it returns `not-evaluated` (`handling.unsupported: true`); non-Python-only targets return `unavailable`/unsupported; no-source targets return `not-applicable`. A runtime guard raises if it ever attempts to auto-pass or auto-fail.

## 4. Coverage versus P0

The six P0 criteria (`framework/criteria/README.md`) cover: naming intent (Ch. 2), function-level one-thing cohesion (Ch. 3), duplication (Ch. 3), code-expressed intent (Ch. 4), function size/nesting complexity (Ch. 3), and context-sensitive comments (Ch. 4). P1 adds representative directions that were not covered:

- **Explicit error handling** (Ch. 7) — new direction `error-handling`.
- **Class-level size and cohesion** (Ch. 10) — extends the existing `cohesion-responsibility` direction from functions to classes; no P0 criterion evaluated classes.
- **Boy Scout improvement** (Ch. 1) — a second context-required principle, formally declared non-operationalizable from a single revision.

P0 criteria, thresholds, evaluator manifests, held-out split, baseline, verification, and portability artifacts were not modified.

## 5. Declared unsupported, non-applicable, and deferred items

- **Boy Scout Rule:** context-required; never auto-passed or auto-failed (see §2–§3).
- **Formatting (Ch. 5):** not adopted as a v0.1.0 criterion. Vertical/horizontal formatting rules are heavily convention- and tool-dependent (formatter ownership, team rules); turning them into a framework rubric without a project style contract would manufacture a rule. Declared deferred rather than operationalized.
- **Boundaries (Ch. 8):** not adopted as a v0.1.0 criterion. Whether a third-party boundary wrapper is justified depends on dependency risk, testability needs, and project architecture; a static rule would over-flag legitimate direct use. Declared deferred.
- **Code Complete (2nd ed.):** bibliographic facts verified, but not cited by any v0.1.0 criterion; no section/page was selected for a derived rule.
- **Semantic cohesion beyond size:** the classes criterion uses method/line limits as a proxy; whether a within-limit class mixes unrelated responsibilities remains human review, not an automatic verdict.
- **Non-Python sources:** P1 reference evaluators support Python only; other languages are reported `unavailable`/unsupported rather than evaluated.
- **Improvement demonstration:** this ticket extends principles, evaluators, and validation evidence; a verified code-quality improvement candidate against the P0 baseline remains a follow-up under #11 rather than being manufactured here.

## 6. Validation evidence and governance

- Public labeled cases: 28 cases across three case sets under `framework/validation/cases/` (`cases.public.code-quality.error-handling` 10, `cases.public.code-quality.classes` 9, `cases.public.code-quality.boy-scout` 9), each with compliant, violating, ambiguous, and out-of-scope categories and recorded labeling provenance.
- Held-out labeled cases: 12 cases on branch `heldout/p1-code-quality` (4 per criterion), manifest `heldout.p1.code-quality@0.1.0`, pinned manifest hash `sha256:aef2c87bcaca1f843b3d7ec3176be5e29017997f3f305368c7fd6ac63815375e`; missing or mismatched held-out data yields `unavailable`, never a pass.
- Validation config: `framework/validation/config.p1-code-quality.json` (`validation.config.p1-code-quality@0.1.0`), thresholds `change_control: approval-required`, identical acceptance thresholds to the P0 baseline (min agreement 1.0, zero FP/FN/unexpected-unknown/forced-verdicts, min repeatability 1.0).
- Validation report: `framework/validation/reports/report.p1.code-quality/0.1.0.json` (`report.p1.code-quality@0.1.0`, status `completed`): public 28 + held-out 12 = 40 cases, agreement 1.0, false positives 0, false negatives 0, repeatability 1.0, `all_required_passed: true`.
- Approval record: `framework/approvals/approval.p1.code-quality/0.1.0.json` pins the three criteria, three evaluator manifests, three public case sets, validation config, and validation report; approver `pkking` (maintainer) is recorded as not author of the new ids.

## 7. Dimension-level findings (non-normative)

Running the three P1 evaluators against this repository at the reviewed branch revision (Python scope: hand-written source excluding tests/fixtures):

- `criterion.code-quality.error-handling.explicit` — **failed** (8 swallowed-exception violations across the current repository scope, mostly pre-existing P0/P1 runtime/tooling fallbacks such as `except ValueError: return False` or `except Exception: return None`, plus unannotated-`None` review candidates reported as evidence). The P1 error-handling evaluator itself was refactored to keep its class within the P1 class limits and to avoid swallowed handlers.
- `criterion.code-quality.classes.small-cohesive` — **failed** (12 of 28 in-scope classes exceed limits: `_DeclarationCollector` has 22 methods, and evaluator classes from P0/P1 performance, quality-assurance, evolvability, and naming exceed 200 lines).
- `criterion.code-quality.boy-scout.improvement` — **not-evaluated** (context-required; no base revision or reviewer context supplied).

No aggregate score is synthesized; these are per-criterion findings with locations and limitations. Uncertainty and constraints: finite hand-authored cases; deterministic rubrics approximate semantic judgments; labels were authored with repository access (not strictly blind); held-out protection is branch separation plus hash pinning, not access control; thresholds are project-chosen and approval-required; mandatory cross-dimensional gates (context-sensitive criteria never auto-verdicted, no aggregate score) are preserved.

## 8. Reproduction

```bash
python3 framework/tools/validate.py
python3 framework/tools/content_hash.py check
python3 -m unittest discover -s framework/tests
python3 framework/tools/validate_evaluators.py \
  --config framework/validation/config.p1-code-quality.json \
  --heldout-dir /path/to/heldout/p1-code-quality/checkout --format text
python3 framework/tools/check_protection.py --base main --head HEAD
```
