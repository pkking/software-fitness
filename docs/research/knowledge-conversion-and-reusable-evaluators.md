# Research: knowledge-conversion approaches and reusable evaluator implementations

- **Ticket:** [#27](https://github.com/pkking/software-fitness/issues/27) (`wayfinder:research`); serves [#2](https://github.com/pkking/software-fitness/issues/2) and [#3](https://github.com/pkking/software-fitness/issues/3).
- **Research date:** 2026-12-26. Sources are linked inline; licenses were checked from repository metadata/LICENSE files on that date.
- **Method / limits:** desk research against primary sources (standards abstracts/previews, first-party docs, specs, papers, source repositories). No tool was executed in this repo; no legal advice is given.

## Bottom line (decisions this supports)

1. **Use a layered conversion chain, not a direct "principle → rule" jump.** The reusable pattern across ISO/IEC 25010/25023, SQUALE, GQM, SEI quality-attribute scenarios, and assurance cases is: *source principle → criterion/claim → practice or check → observable evidence/measure*, with explicit context, assumptions, and exceptions at each step ([ISO/IEC 25010:2023](https://webstore.iec.ch/en/publication/90024), [SQUALE](https://rmod-files.lille.inria.fr/Team/Texts/Papers/Mord09b-TechReport-Squale.pdf), [GQM](https://www.cs.umd.edu/~basili/publications/technical/T89.pdf), [SEI ATAM](https://www.sei.cmu.edu/library/atam-method-for-architecture-evaluation/), [GSN](https://scsc.uk/gsn)).
2. **Operational rules need more than a predicate.** Semgrep, ESLint, Checkstyle, and OPA all make rule identity, rationale/message, severity, scope/exceptions, test fixtures, and machine-readable output first-class ([Semgrep](https://docs.semgrep.dev/writing-rules/rule-syntax), [ESLint](https://eslint.org/docs/latest/extend/custom-rules), [Checkstyle](https://checkstyle.org/config.html), [OPA](https://www.openpolicyagent.org/docs/latest/policy-language/)). Mirror those fields in the criteria schema.
3. **Prefer deterministic checks where they fit; treat LLM judges as validated candidates, not oracles.** First-party guidance ranks code-based grading first, then human, then LLM-based grading, and says to test LLM-grader reliability before scaling ([Anthropic](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests), [OpenAI](https://developers.openai.com/api/docs/guides/graders)). Judge reliability must be measured against human labels and bias/reproducibility checks; strong judges can be near-random on hard correctness pairs ([MT-Bench](https://arxiv.org/abs/2306.05685), [G-Eval](https://arxiv.org/abs/2303.16634), [JudgeBench](https://arxiv.org/abs/2410.12784), [survey](https://arxiv.org/abs/2411.15594)).
4. **Reuse permissively licensed tools via subprocess + JSON/SARIF, not by importing their code.** MIT/Apache-2.0/BSD tools can be reused with attribution/notice obligations; GPL/LGPL tools (Pylint, Checkstyle, Semgrep engine) should stay external processes to avoid combined-work obligations; source-available rules/code (Semgrep-maintained rules, SonarSource, CodeQL CLI) must not be vendored or redistributed. SARIF 2.1.0 is the portable evidence envelope ([SARIF](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html), [FSF GPL FAQ](https://www.fsf.org/licensing/licenses/gpl-faq.html)).

---

## 1. Existing approaches for converting engineering principles into traceable, reviewable criteria

### 1.1 Quality models and measurement frameworks

- **ISO/IEC 25010:2023 (SQuaRE product quality model)** defines a reference model of **nine characteristics** (subdivided into subcharacteristics) for specifying, measuring, and evaluating product quality; it explicitly supports eliciting requirements, identifying testing objectives, identifying quality-control and acceptance criteria, and establishing measures ([IEC webstore abstract](https://webstore.iec.ch/en/publication/90024)). The 2023 revision adds **Safety** and replaces **Usability** and **Portability** with **Interaction capability** and **Flexibility** ([ISO/IEC 25010:2023 preview, Foreword](https://cdn.standards.iteh.ai/samples/78176/13ff8ea97048443f99318920757df124/ISO-IEC-25010-2023.pdf)). Useful as a *vocabulary and completeness check*, not as ready-made code rules.
- **ISO/IEC 25023:2016** supplies measures and measurement functions for the 25010 quality characteristics ([ISO page](https://www.iso.org/standard/35747.html)). Its scope statement says it **does not assign value ranges to rated levels or compliance grades**, because those depend on the system/product context ([ISO/IEC 25023 DIS preview](https://cdn.standards.iteh.ai/samples/35747/a73b3f44f1584ea4b87b4f278411cade/ISO-IEC-25023-2016.pdf)). Important for us: **thresholds are project decisions**, not standard-mandated constants. Note also that 25023:2016's measure categories still follow the 2011 names (usability, portability), so it maps only partially to 25010:2023.
- **SQUALE (practice-based industrial quality model)** inserts a **practices** level between raw measures and criteria, yielding four levels: **factors → criteria → practices → measures**. Practices translate metrics/tool reports/audits into actionable technical guidelines; marks use an ISO 9126-style `[0, 3]` scale; a "stress function" can emphasize bad values rather than averaging them away; a "roundtrip model" traces high-level marks back to concrete code entities. It was validated industrially (Air France-KLM, PSA Peugeot-Citroën; >100 projects, >7 MLOC) ([Mordal-Manet et al., SQUALE long paper](https://rmod-files.lille.inria.fr/Team/Texts/Papers/Mord09b-TechReport-Squale.pdf)). Directly relevant: separate *what is measured* from *the actionable practice* and keep evidence locatable to code.

### 1.2 Goal-driven and scenario-driven derivation

- **GQM (Goal–Question–Metric)** defines a goal by **purpose, issue, object, and viewpoint**, then derives questions and metrics that answer them ([Basili, Caldiera, Rombach, *The Goal Question Metric Approach*](https://www.cs.umd.edu/~basili/publications/technical/T89.pdf)). Useful template for making the *viewpoint* and *purpose* explicit in each criterion, and for keeping a traceable link from goal to metric.
- **SEI ATAM and quality-attribute scenarios** evaluate architectures against quality-attribute goals using concrete scenarios. A quality-attribute scenario has six parts: **stimulus source, stimulus, artifact, environment, response, response measure** ([SEI, *Software Architecture Design*](https://www.sei.cmu.edu/documents/2922/2007_017_001_22589.pdf); [ATAM report CMU/SEI-2000-TR-004](https://www.sei.cmu.edu/library/atam-method-for-architecture-evaluation/)). Useful pattern: turn a vague principle into a *situation + artifact + expected response + observable measure*, including the environment/applicability conditions.

### 1.3 Requirements quality, traceability, and assurance cases

- **ISO/IEC/IEEE 29148:2018** defines the construct of a good requirement and its attributes/characteristics, and covers requirements traceability (derivation upward and allocation/flow-down downward) ([IEEE SA](https://standards.ieee.org/ieee/29148/6937/), [ISO](https://www.iso.org/standard/72089.html)). Its "verifiable" requirement characteristic maps to concrete verification methods.
- **NASA Systems Engineering Handbook §5.3** names four verification methods — **inspection, analysis, demonstration, test** — distinguishes verification ("was the end product realized right?") from validation ("was the right end product realized?"), and requires a verification report that records the requirement, bidirectional traceability, method, results, pass/fail, and discrepancies ([NASA 5.3 Product Verification](https://www.nasa.gov/reference/5-3-product-verification/)). This is a clean precedent for recording *method + evidence + outcome + limitations* per criterion.
- **GSN (Goal Structuring Notation), Community Standard v3** is an argumentation notation linking requirements, claims/goals, strategies, context, assumptions, and evidence/solutions; goals decompose into sub-goals until supported by direct evidence ([SCSC GSN Standard](https://scsc.uk/gsn-standard), [GSN in a Nutshell](https://scsc.uk/in-a-nutshell)). It is published under **CC BY 4.0** ([SCSC GSN licensing](https://scsc.uk/gsn)). Useful for the *reviewable rationale* layer: a criterion is a claim supported by evidence, with explicit context and assumptions, not a bare rule.

### 1.4 Rule-authoring formats as evidence of operationalizability

| Format | Traceability / identity fields | Scope, exceptions, fixes | Testability / validation |
|---|---|---|---|
| **Semgrep YAML** | required `id`, `message`, `severity`, `languages`, and pattern operator; optional arbitrary `metadata` (e.g., CWE/OWASP), `min-version`/`max-version` ([docs](https://docs.semgrep.dev/writing-rules/rule-syntax)) | `paths` include/exclude, `pattern-not*`, `fix`, `options` ([docs](https://docs.semgrep.dev/writing-rules/rule-syntax)) | Rule test files annotate expected `ruleid:` and `ok:` cases ([docs](https://docs.semgrep.dev/contributing/contributing-to-semgrep-rules-repository)) |
| **ESLint custom rule** | `meta.type`, `meta.docs.description`, `meta.messages` (message IDs), `meta.schema` (options) ([docs](https://eslint.org/docs/latest/extend/custom-rules)) | options schema, `fixable: "code" \| "whitespace"`, fix function ([docs](https://eslint.org/docs/latest/extend/custom-rules)) | `RuleTester` with `valid` and `invalid` cases ([docs](https://eslint.org/docs/latest/extend/custom-rules)) |
| **Checkstyle XML** | module tree rooted at `Checker`, checks under `TreeWalker`, properties, `id`, custom messages, severity ([docs](https://checkstyle.org/config.html)) | per-module properties/severity, filters that accept/filter audit events ([docs](https://checkstyle.org/config.html)) | check modules operate on a Java AST; configuration is declarative XML ([docs](https://checkstyle.org/config.html)) |
| **OPA / Rego** | declarative rules grouped into packages; `deny`/`allow` documents; rule bodies express assertions over `input`/`data` ([docs](https://www.openpolicyagent.org/docs/latest/policy-language/)) | incremental rules, `default` values, negation, `with` mocks ([docs](https://www.openpolicyagent.org/docs/latest/policy-language/)) | rules are testable as queries; Conftest applies policies to config files ([Conftest](https://github.com/open-policy-agent/conftest)) |

**Synthesis:** an operational criterion needs at minimum: stable ID, human rationale/message, severity/authority, applicability/scope, exceptions/suppressions, machine-checkable predicate, positive and negative examples, remediation/fix hint, and a version/compatibility marker.

### 1.5 LLM-as-a-judge patterns and validation practices

**Patterns in use**

- **Rubric + chain-of-thought + structured verdict.** G-Eval uses chain-of-thought and a form-filling paradigm, and reports Spearman 0.514 with humans on summarization while flagging bias toward LLM-generated text ([G-Eval](https://arxiv.org/abs/2303.16634)). DeepEval exposes `criteria`, `evaluation_steps`, `rubric`, `threshold`, and explicitly warns G-Eval is **not deterministic** ([DeepEval](https://deepeval.com/docs/metrics-llm-evals)). Promptfoo exposes `llm-rubric`, `g-eval`, `agent-rubric` (a coding-agent grader that can inspect workspace/tool evidence), `model-graded-closedqa`, and `factuality` ([Promptfoo model-graded](https://www.promptfoo.dev/docs/configuration/expected-outputs/model-graded/)).
- **Evidence-bounded grading.** Inspect AI's `model_graded_qa` / `model_graded_fact` take a `{criterion}` from `Sample.target`, use randomized field markers (`grader_nonce`) and delimiter rewriting against prompt injection, and support multiple grader models with majority reduction ([Inspect model grading](https://inspect.aisi.org.uk/model-graded.html)). Its scoring docs separate text-matching scorers from model-graded scorers ([Inspect scorers](https://inspect.aisi.org.uk/scorers.html)).
- **Structured grading output.** OpenAI's grader format returns both a numeric `result` and a `steps[]` reasoning trace, and supports `string_check`, `text_similarity`, `score_model`, and `python` graders ([OpenAI graders](https://developers.openai.com/api/docs/guides/graders)).

**Validation practices**

- **Rank methods by reliability:** Anthropic recommends code-based grading first (exact/string match), human grading second, LLM-based grading third, and says to "test to ensure reliability first, then scale"; it also recommends detailed rubrics, explicit output labels, reasoning-capable graders, and held-out evals ([Anthropic eval docs](https://platform.claude.com/docs/en/test-and-evaluate/develop-tests)).
- **Calibrate the grader against human expert grades.** OpenAI advises building a "model grader eval" from detailed task prompts, model/human answers, and ground-truth grades; verify the grader orders answers like human experts; avoid skewed label distributions; use few-shot examples; "use an LLM-as-a-judge when code falls short" ([OpenAI graders](https://developers.openai.com/api/docs/guides/graders)). Inspect recommends `temperature=0` where supported, a `seed` where supported, and multiple `epochs` to inspect grade variance ([Inspect reproducible grading](https://inspect.aisi.org.uk/model-graded.html)).
- **Measure agreement with human labels.** Cohen's kappa is the classic chance-corrected agreement coefficient for nominal ratings ([Cohen 1960](https://journals.sagepub.com/doi/10.1177/001316446002000104)); Landis & Koch provide descriptive agreement bands ([Landis & Koch 1977](https://doi.org/10.2307/2529310)). The LLM-judge survey treats agreement with human judgments, consistency, and bias/robustness as core reliability dimensions ([Gu et al., survey](https://arxiv.org/abs/2411.15594)).
- **Check known biases and failure modes.** MT-Bench reports position, verbosity, and self-enhancement biases plus limited reasoning ability, while finding GPT-4 reached >80% agreement with human preferences on its benchmarks ([Zheng et al.](https://arxiv.org/abs/2306.05685)). JudgeBench reports that on challenging correctness pairs (including coding), strong judges such as GPT-4o performed only slightly better than random guessing ([Tan et al.](https://arxiv.org/abs/2410.12784)). CodeJudge targets semantic code correctness without tests using "slow thinking" prompting and reports gains over prior LLM-based code evaluators ([Tong & Zhang](https://arxiv.org/abs/2410.02184)).
- **Keep deterministic fallbacks.** Inspect returns `Score.unscored(reason="grader_failed")` for unparseable verdicts rather than guessing ([Inspect](https://inspect.aisi.org.uk/model-graded.html)); Promptfoo treats a response with neither verdict nor finite score as a grader error and fails negated assertions too ([Promptfoo troubleshooting](https://www.promptfoo.dev/docs/configuration/expected-outputs/model-graded/)).

### 1.6 Resulting conversion chain for this repo

```text
authorized source (edition + section)
  -> principle (own paraphrase, authority, context/assumptions)
  -> criterion (applicability, exceptions, compliance/violation/insufficient-evidence/non-applicability definitions)
  -> practice / check (deterministic rule | evidence-based semantic rubric | unsupported)
  -> evidence + outcome + limitations (SARIF/JSON, file:line, tool/evaluator identity)
```

Design rules that follow from the sources above:

- **Record source and interpretation separately.** ISO standards are copyrighted; record edition/section and our own paraphrase, never reproduce text ([ISO copyright notice](https://cdn.standards.iteh.ai/samples/78176/13ff8ea97048443f99318920757df124/ISO-IEC-25010-2023.pdf); repo standing preference in [#16](https://github.com/pkking/software-fitness/issues/16)).
- **Do not bake in universal thresholds.** 25023 explicitly declines to assign grades/thresholds ([ISO/IEC 25023 preview](https://cdn.standards.iteh.ai/samples/35747/a73b3f44f1584ea4b87b4f278411cade/ISO-IEC-25023-2016.pdf)); thresholds should be project-configurable and approved.
- **Model explicit non-applicability and insufficient evidence.** GQM viewpoint/context, ATAM environment, GSN context/assumptions, and Inspect's `unscored` outcome all show that "cannot determine" must be a first-class result, not coerced to pass/fail.
- **Keep a practice layer with remediation.** SQUALE's practice layer and Semgrep/ESLint `message`/`fix` fields show that actionable guidance belongs with the check, not in a separate document.

---

## 2. Existing deterministic checks and evidence-based semantic evaluators

### 2.1 Deterministic static-analysis checks

Licenses are from repository metadata/LICENSE files on 2026-12-26 unless noted.

| Tool | Language / runtime | License | Machine-readable output | Good for | Limits / notes |
|---|---|---|---|---|---|
| Python stdlib `ast`, `tokenize`, `symtable`, `compile` | Python 3 stdlib | PSF-2.0 ([Python license](https://docs.python.org/3/license.html)) | Custom JSON (you build it) | Naming, structure, imports, docstrings, AST-shape checks; zero third-party deps | You own the rule logic, tests, and maintenance ([ast docs](https://docs.python.org/3/library/ast.html)) |
| **Radon** | Python | MIT ([repo](https://github.com/rubik/radon)) | JSON (`radon cc -j`, etc.) | Cyclomatic complexity, raw SLOC/comment metrics, Halstead, Maintainability Index; rank A–F ([README](https://github.com/rubik/radon)) | Metric thresholds are defaults/conventions, not validated quality gates |
| **Ruff** | Python (Rust binary) | MIT ([repo](https://github.com/astral-sh/ruff)) | `json`, `sarif`, `junit`, `pylint`, `rdjson`, etc. via `--output-format` ([docs](https://docs.astral.sh/ruff/configuration/)) | Fast lint/rule checks; many rule families; autofix | Rule semantics are linter conventions; not a semantic judge |
| **Flake8 / Pyflakes / mccabe** | Python | MIT (per LICENSE files in [flake8](https://github.com/PyCQA/flake8), [pyflakes](https://github.com/PyCQA/pyflakes), [mccabe](https://github.com/PyCQA/mccabe)) | Text by default; JSON via plugin/reporter | Plugin-style checks, complexity (`mccabe`) | Smaller rule sets; plugin quality varies |
| **Pylint (+ astroid)** | Python | **GPL-2.0** ([repo](https://github.com/pylint-dev/pylint)); astroid **LGPL-2.1** ([repo](https://github.com/pylint-dev/astroid)) | `json`, `json2`, `junit`, `github`, custom reporters ([docs](https://pylint.pycqa.org/en/stable/user_guide/usage/output.html)) | Broad Python lint, naming, design checks | **Do not import into MIT code**; invoke as a separate process ([FSF GPL FAQ](https://www.fsf.org/licensing/licenses/gpl-faq.html)) |
| **Bandit** | Python | Apache-2.0 ([repo](https://github.com/PyCQA/bandit)) | JSON, XML, CSV, **SARIF** ([docs](https://bandit.readthedocs.io/en/latest/formatters/sarif.html)) | Security-oriented AST checks | Security focus, not general quality |
| **Vulture** | Python | MIT ([repo](https://github.com/jendrikseipp/vulture)) | Text/JSON via CLI | Dead-code detection | Heuristic; false positives on dynamic code |
| **Semgrep CE** | Multi-language (Python, JS/TS, Go, Java, Rust, etc.) | Engine **LGPL-2.1**; Semgrep-maintained rules **Semgrep Rules License v1.0** ([docs](https://docs.semgrep.dev/licensing)) | JSON, **SARIF** (`--sarif`) ([docs](https://docs.semgrep.dev/customize-semgrep-ce)) | Structural pattern matching across languages, constant propagation, custom rules | Engine LGPL; maintained rules are **internal-business-use only, no redistribution/SaaS** ([rules license](https://semgrep.dev/legal/rules-license/)); some operators require proprietary engine ([rule syntax](https://docs.semgrep.dev/writing-rules/rule-syntax)) |
| **ESLint** | JS/TS (Node) | MIT ([repo](https://github.com/eslint/eslint)) | JSON built-in; SARIF via formatter package | JS/TS lint and custom rules | Node runtime; core rules not public extension API ([docs](https://eslint.org/docs/latest/extend/custom-rules)) |
| **Checkstyle** | Java (JVM) | LGPL-2.1 ([repo](https://github.com/checkstyle/checkstyle)) | XML/plain text (SARIF via converter) | Java style/structure checks; declarative XML config | LGPL; JVM toolchain; style-focused |
| **PMD / CPD** | Java and others | BSD-style ([LICENSE](https://github.com/pmd/pmd/blob/main/LICENSE)) | XML/JSON via reporters | Rules and copy-paste detection (CPD) | Heavier JVM setup |
| **Clippy** | Rust | Apache-2.0 ([repo](https://github.com/rust-lang/rust-clippy)) | JSON via Cargo diagnostics | Rust lint | Rust toolchain required |
| **Staticcheck** | Go | MIT ([repo](https://github.com/dominikh/go-tools)) | JSON (`-f json`) | Go static analysis | Go toolchain required |
| **CodeQL** | Multi-language | Queries MIT; CLI **proprietary** ([license note](https://github.com/github/codeql/blob/main/docs/codeql/reusables/license-note.rst), [CLI license](https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md)) | SARIF | Deep semantic queries | Free only for OSI open-source codebases (CI on GitHub.com); commercial license otherwise; not for general private-code reuse |
| **SonarSource sonar-python** | Python | **Sonar Source-Available License v1.0** ([LICENSE](https://github.com/SonarSource/sonar-python/blob/master/LICENSE.txt)) | Sonar reports | Python rules | Not OSI open source; do not vendor/redistribute; rules/analyzers are source-available |
| **Lizard** | Multi-language | MIT-style ([LICENSE](https://github.com/terryyin/lizard/blob/master/LICENSE.txt)) | CSV/HTML | Cyclomatic complexity, NLOC, function metrics across languages | Metric-only; no rule framework |
| **jscpd** | Multi-language (Node) | MIT ([repo](https://github.com/kucherenko/jscpd)) | JSON/HTML | Duplication detection | Token-based; thresholds configurable |
| **coverage.py** | Python | Apache-2.0 ([repo](https://github.com/coveragepy/coveragepy)) | JSON/XML/HTML | Line/branch coverage evidence | Coverage ≠ test quality |

**Recommendation for the Python-stdlib reference CLI:** implement criteria checks with `ast`/`tokenize` first; optionally shell out to **Ruff** (JSON/SARIF) and **Radon** (JSON) as external adapters. Use Pylint/Checkstyle/Semgrep CE only as external processes, and never vendor Semgrep-maintained rules, SonarSource code/rules, or the CodeQL CLI.

### 2.2 Evidence-based semantic evaluator implementations

| Implementation | Runtime | License | Reusable pattern | Limits |
|---|---|---|---|---|
| **Inspect AI** (UK AISI) | Python | MIT ([repo](https://github.com/UKGovernmentBEIS/inspect_ai)) | Built-in `model_graded_qa`/`model_graded_fact`, custom scorers, multiple graders with majority, nonce injection defenses, logs, `stderr`, epochs, re-scoring ([scorers](https://inspect.aisi.org.uk/scorers.html), [model grading](https://inspect.aisi.org.uk/model-graded.html)) | General LLM-eval harness; you still supply criterion text, code context, and evidence-validation logic |
| **Promptfoo** | Node/TS | MIT ([repo](https://github.com/promptfoo/promptfoo)) | YAML config; deterministic assertions (`equals`, `contains`, `regex`, `is-json`, `javascript`, `python`) and model-graded (`llm-rubric`, `g-eval`, `agent-rubric`); weights, thresholds, assertion templates, named/derived metrics, grader pinning ([assertions](https://www.promptfoo.dev/docs/configuration/expected-outputs/), [model-graded](https://www.promptfoo.dev/docs/configuration/expected-outputs/model-graded/)) | Node runtime; model-graded assertions need provider credentials and are non-deterministic; `agent-rubric` needs workspace/tool setup |
| **DeepEval** | Python (and TS) | Apache-2.0 ([repo](https://github.com/confident-ai/deepeval)) | `GEval` with `criteria`/`evaluation_steps`/`rubric`/`threshold`; explicit non-determinism warning; `DAGMetric` as more deterministic alternative ([docs](https://deepeval.com/docs/metrics-llm-evals)) | LLM-judge scoring remains probabilistic; extra dependency stack |
| **OpenAI Evals** | Python | MIT ([repo](https://github.com/openai/evals)) | `modelgraded` eval classes; grader types `string_check`, `text_similarity`, `score_model`, `python`; reasoning steps; validate against human expert grades ([graders docs](https://developers.openai.com/api/docs/guides/graders)) | OpenAI docs state hosted Evals shuts down 2026-11-30 and fine-tuning grader endpoints 2026-12-15; do not build a hard dependency on hosted Evals |
| **Prometheus 2** | Python + open evaluator LM weights | Code repo Apache-2.0 ([repo](https://github.com/prometheus-eval/prometheus-eval)); model-weight license **not verified** | Open evaluator LM for direct assessment and pairwise ranking with user-defined criteria ([paper](https://arxiv.org/abs/2405.01535)) | Requires model hosting/GPU; model-weight terms must be checked before redistribution |
| **CodeJudge** | Python | Apache-2.0 ([repo](https://github.com/VichyTong/CodeJudge)) | LLM semantic correctness evaluation of code without tests; "slow thinking" prompting ([paper](https://arxiv.org/abs/2410.02184)) | Research code; not a governed evaluator; validate before use |
| **SWE-bench** | Python (Docker) | MIT ([repo](https://github.com/SWE-bench/SWE-bench)) | Execution/test-based semantic verification on real issues | Repository/environment heavy; tests are ground truth |
| **EvalPlus** | Python | Apache-2.0 ([repo](https://github.com/evalplus/evalplus)) | Test-augmented code evaluation | Benchmark-oriented; requires execution sandbox |

**Minimal evidence-based semantic evaluator pattern for this repo:** pass the criterion (with source paraphrase and applicability), the exact artifact excerpt(s), and a required JSON schema (`outcome`, `evidence[]` with `path`/`line`/`excerpt`, `limitations[]`, `confidence`); validate that every cited location exists and matches the excerpt; return `insufficient_evidence` when the criterion cannot be decided; treat the result as a candidate until the validation harness approves it (see [#3](https://github.com/pkking/software-fitness/issues/3), [#21](https://github.com/pkking/software-fitness/issues/21)).

### 2.3 Supporting test- and property-based evaluators

- **Hypothesis** (MPL-2.0) for property-based tests derived from principles ([repo](https://github.com/HypothesisWorks/hypothesis)).
- **Mutation testing**: mutmut (BSD-3-Clause, [repo](https://github.com/boxed/mutmut)), cosmic-ray (MIT, [repo](https://github.com/sixty-north/cosmic-ray)), StrykerJS (Apache-2.0, [repo](https://github.com/stryker-mutator/stryker-js)), PIT (Apache-2.0, [repo](https://github.com/hcoles/pitest)) as evidence for test strength.
- **coverage.py** (Apache-2.0) as coverage evidence, not as a quality verdict.

These are useful as *evidence producers* for criteria such as "tests exercise complex methods" (a SQUALE-style practice), not as drop-in criterion evaluators.

### 2.4 Portable evidence envelope: SARIF 2.1.0

SARIF is an OASIS Standard (v2.1.0 + Errata 01, 2023) for static-analysis tool output; its goals include aggregating results from heterogeneous tools and capturing information useful for assessing compliance with policy or certification standards ([SARIF spec](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)). Relevant fields:

- `runs[].tool.driver` (tool identity/version), `runs[].results[]` with `ruleId`, `level`, `message`, `locations`/`relatedLocations`, `partialFingerprints`, `suppressions`, `baselineState`, `fixes`, `properties` ([SARIF §3.27, §3.49](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)).
- **Taxonomies** (`runs[].taxonomies`, `supportedTaxonomies`) allow classifying results against a taxonomy — a natural place to map tool rules to criterion IDs ([SARIF §3.14.8, §3.19.3](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)).
- The spec includes guidance on **producing deterministic SARIF** (stable ordering, avoiding absolute paths, handling inherently non-deterministic tools) ([SARIF Appendix F](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)).
- The spec is provided under OASIS RF on RAND terms and may be copied/implemented with the copyright notice retained ([SARIF §1.1 and Notices](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)).

**Decision:** define our own language-neutral result contract (criterion ID/version, evaluator ID/version, outcome, evidence, limitations) and make SARIF 2.1.0 a *supported export/import adapter* rather than the internal contract. This keeps Python-stdlib CLI simple while remaining compatible with linters and CI.

### 2.5 Licensing constraints for reuse

| Category | Examples (verified) | Practical constraint |
|---|---|---|
| **Permissive** (MIT, Apache-2.0, BSD) | Radon, Ruff, Flake8, Pyflakes, mccabe, Bandit, Vulture, ESLint, Clippy, Staticcheck, OPA, Conftest, Inspect AI, Promptfoo, DeepEval, SWE-bench, EvalPlus, coverage.py, jscpd, lizard, mutmut | Reuse/vendor with attribution and license notice; Apache-2.0 adds patent grant and NOTICE obligations ([Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0)) |
| **Weak copyleft** (LGPL-2.1, MPL-2.0) | Checkstyle (LGPL-2.1), Semgrep CE engine (LGPL-2.1), astroid (LGPL-2.1), Hypothesis (MPL-2.0) | Keep as separate processes/libraries where possible; modifications to covered files/library require sharing those changes; MPL-2.0 is file-level copyleft ([MPL 2.0 FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/)) |
| **Strong copyleft** (GPL-2.0) | Pylint (GPL-2.0) | Do **not** import/link into MIT code; invoking as a separate process is the lower-risk path ([FSF GPL FAQ](https://www.fsf.org/licensing/licenses/gpl-faq.html)) |
| **Source-available / proprietary** | Semgrep-maintained rules (Semgrep Rules License v1.0: internal business use only, no distribution/SaaS), SonarSource sonar-python (Sonar Source-Available License v1.0), CodeQL CLI (proprietary; free for OSI open-source on GitHub.com) | Do not vendor, redistribute, or embed in a competing product/SaaS; check terms per tool ([Semgrep rules license](https://semgrep.dev/legal/rules-license/), [Sonar LICENSE](https://github.com/SonarSource/sonar-python/blob/master/LICENSE.txt), [CodeQL license note](https://github.com/github/codeql/blob/main/docs/codeql/reusables/license-note.rst)) |
| **Standards / specs** | ISO/IEC 25010/25023/29148 (copyrighted, purchase), SARIF (OASIS RF on RAND, copy with notice), GSN (CC BY 4.0) | Record edition/section + own paraphrase; never reproduce ISO text; attribute GSN; retain OASIS notice ([ISO preview notice](https://cdn.standards.iteh.ai/samples/78176/13ff8ea97048443f99318920757df124/ISO-IEC-25010-2023.pdf), [SCSC GSN](https://scsc.uk/gsn)) |

**Caveat:** the FSF FAQ notes that whether two modules are separate programs is ultimately a legal question that depends on communication mechanism *and* semantics; pipes, sockets, and command-line arguments normally indicate separate programs, but intimate data exchange can blur the line ([FSF GPL FAQ](https://www.fsf.org/licensing/licenses/gpl-faq.html)). This note is not legal advice; confirm before distributing any combined work.

---

## 3. Recommendations feeding criteria/evaluator design

1. **Criteria contract:** require `id`, `version`, `source` (edition + section + paraphrase), `interpretation`, `authority`, `applicability`, `exceptions`, `evidence_spec`, `outcomes` (compliant/violating/insufficient-evidence/non-applicable), `evaluator_binding` (`deterministic` | `semantic` | `unsupported`), and `approval` metadata. This matches ISO 25010/25023's separation of model/measure and SQUALE's practice layer.
2. **Conversion method:** derive each criterion using a GQM-style goal statement (purpose/issue/object/viewpoint) and an ATAM-style scenario (source/stimulus/artifact/environment/response/measure) where applicable; record assumptions and context as in GSN.
3. **Evaluator binding:** bind deterministic criteria to stdlib/Ruff/Radon checks (external process, JSON/SARIF); bind context-sensitive criteria to a semantic evaluator with structured evidence and `insufficient_evidence`; mark the rest `unsupported` rather than inventing a rule (per [#2](https://github.com/pkking/software-fitness/issues/2) boundary).
4. **Validation harness:** held-out human-labeled examples; per-criterion agreement (percent agreement and Cohen's kappa), bias probes (ordering/verbosity/self-preference where applicable), repeated epochs, prompt-injection checks, and grader-failure handling; retain the criterion and evaluator versions and hashes ([#21](https://github.com/pkking/software-fitness/issues/21)). Use descriptive agreement bands, not universal pass thresholds ([Landis & Koch](https://doi.org/10.2307/2529310)).
5. **Runtime/portability:** keep the reference CLI Python-3-stdlib only; expose optional adapters for Ruff/Radon/Inspect/Promptfoo/DeepEval via subprocess or an external command; keep all contracts as Markdown/YAML/JSON (repo standing preference in [#16](https://github.com/pkking/software-fitness/issues/16)).
6. **Evidence identity:** include tool/evaluator name+version, rule/grader ID, model/version+prompt hash (for semantic evaluators), seed/temperature, and content hashes; SARIF `partialFingerprints` and `properties` can carry criterion/evaluator IDs ([SARIF](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)).

---

## 4. Uncertainty and what was NOT verified

- **ISO/IEC 25010:2023 full text not purchased.** Verified: IEC abstract, iTeh preview (Foreword + early Clause 3 terms), and the change list (Safety added; Usability/Portability replaced). Exact subcharacteristic definitions beyond the preview were not read.
- **ISO/IEC 25023:2016 full text not purchased.** Verified via ISO abstract and a 2015 DIS preview (not the final 2016 edition): measure categories, measure-format section, and the statement that it does not assign grades/thresholds. The concrete maintainability measure list and any mapping to 25010:2023 were not extracted.
- **ISO/IEC/IEEE 29148:2018 full text paywalled.** The "good requirement" characteristics and traceability definition were paraphrased from the IEEE SA/ISO abstracts and search-indexed excerpts; exact clause numbers were not verified.
- **SEI ATAM report PDF was blocked during download.** ATAM identity (CMU/SEI-2000-TR-004) and quality-attribute scenario structure were verified from the SEI library page and SEI's *Software Architecture Design* document (search-indexed excerpt); ATAM step details/utility-tree specifics were not read from the report.
- **GQM original PDF is a scanned image.** The goal template (purpose, issue, object, viewpoint) was verified from search-indexed excerpts of the UMD PDF, not OCR of the file itself.
- **GSN standard PDF could not be downloaded** (site returned HTML). Version 3 status, CC BY 4.0 license, and element descriptions were verified from SCSC pages; exact normative element definitions in SCSC-141C were not read.
- **No tool was executed or benchmarked.** Output-format claims (JSON/SARIF) come from docs, not from running tools in this repo. Versions will drift.
- **Licenses checked via GitHub API/LICENSE files as of 2026-12-26**, not by legal review. Model-weight licenses (e.g., Prometheus 2) were not verified. API/provider terms (OpenAI, Anthropic) were not reviewed.
- **OpenAI hosted Evals retirement dates** (2026-11-30) and fine-tuning grader endpoint shutdown (2026-12-15) are as stated in OpenAI's docs on the research date; re-check before relying on them.
- **Not verified / omitted:** CodeBERTScore, CodeBLEU, CrystalBLEU licenses and implementations; Sonar rule metadata licensing; ISO/IEC 25030; INCOSE guides; formal-methods tools (Dafny/Frama-C/JML). These may be worth a follow-up if criteria require them.
- **Agreement thresholds are conventions, not standards:** Cohen's kappa and Landis & Koch bands are descriptive statistics; no universal acceptance cutoff was found or assumed.
