"""Reference evaluators for P1 architecture-fitness criteria.

All three evaluators are deterministic and read one project-convention JSON
record from the pinned target tree:

  - architecture/scenarios.json  (quality-attribute scenarios)
  - architecture/boundaries.json (declared layer/dependency rules)
  - architecture/decisions.json  (architecture decisions and trade-offs)

The record formats are documented in docs/dimensions/architecture-fitness.md.
No verdict is manufactured when a record is missing, malformed, or too
ambiguous to interpret: those cases route to not-applicable or not-evaluated
per the approved criterion definitions. Approved exception records may be
supplied through evaluator_config.
"""

import ast
import fnmatch
import json
import re
from collections import Counter
from pathlib import Path

from ..contract import evidence_item
from .base import Evaluator
from .common import parse_python, reproduce_command

SCENARIOS_REL_PATH = "architecture/scenarios.json"
BOUNDARIES_REL_PATH = "architecture/boundaries.json"
DECISIONS_REL_PATH = "architecture/decisions.json"

SCENARIO_REQUIRED_PARTS = (
    "id",
    "quality_attribute",
    "source",
    "stimulus",
    "artifact",
    "environment",
    "response",
    "response_measure",
)
DECISION_REQUIRED_TEXT = (
    "id",
    "title",
    "context",
    "decision",
    "rationale",
    "consequences",
)


def _threshold(criterion, parameter):
    thresholds = criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _record_path(target, rel_path):
    root = Path(target.target)
    if root.is_file():
        root = root.parent
    return root / rel_path


def _read_record(target, rel_path):
    """Return (path, doc, error). Missing file -> (None, None, None)."""
    path = _record_path(target, rel_path)
    if not path.is_file():
        return None, None, None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return path, None, str(exc)
    if not isinstance(doc, dict):
        return path, None, "record root is not a JSON object"
    return path, doc, None


def _module_key(rel_path):
    path = rel_path[:-3] if rel_path.endswith(".py") else rel_path
    parts = [part for part in path.split("/") if part]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _path_matches(rel_path, pattern):
    if not pattern:
        return False
    pattern = str(pattern)
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return rel_path == prefix or rel_path.startswith(prefix + "/")
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatchcase(rel_path, pattern)
    return rel_path == pattern or rel_path.startswith(pattern.rstrip("/") + "/")


def _collect_imports(tree, rel_path, module_map):
    """Return (resolved_edges, dynamic_calls).

    resolved_edges: list of (lineno, target_rel, display_name) for imports that
    resolve to an in-scope Python module at the pinned revision.
    dynamic_calls: list of (lineno, description) for statically unresolvable
    import calls.
    """
    package_parts = [part for part in rel_path.split("/")[:-1] if part]
    resolved = []
    dynamic = []

    def resolve(candidate):
        return module_map.get(candidate)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                raw = alias.name
                target_rel = resolve(raw)
                if target_rel:
                    resolved.append((getattr(node, "lineno", 0), target_rel, raw))
        elif isinstance(node, ast.ImportFrom):
            level = node.level or 0
            module = node.module or ""
            if level:
                base_parts = package_parts[: max(len(package_parts) - (level - 1), 0)]
                if module:
                    base_parts = base_parts + module.split(".")
            else:
                base_parts = module.split(".") if module else []
            display = f"{'.' * level}{module}" if module else "." * level
            for alias in node.names:
                if alias.name == "*":
                    candidates = [".".join(base_parts)]
                else:
                    candidates = [
                        ".".join(base_parts + [alias.name]),
                        ".".join(base_parts),
                    ]
                target_rel = None
                for candidate in candidates:
                    target_rel = resolve(candidate)
                    if target_rel:
                        break
                if target_rel:
                    resolved.append(
                        (
                            getattr(node, "lineno", 0),
                            target_rel,
                            f"{display}.{alias.name}" if display else alias.name,
                        )
                    )
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "__import__":
                dynamic.append(
                    (getattr(node, "lineno", 0), "dynamic import via __import__")
                )
            elif isinstance(func, ast.Attribute) and func.attr == "import_module":
                dynamic.append(
                    (getattr(node, "lineno", 0), "dynamic import via import_module")
                )
    resolved.sort(key=lambda item: (item[0], item[1], item[2]))
    return resolved, dynamic


def _config_exceptions(config, key_field):
    records = []
    if not isinstance(config, dict):
        return records
    for item in config.get("exceptions", []) or []:
        if isinstance(item, dict) and _nonempty_str(item.get(key_field)):
            records.append(item)
    return records


class ScenarioEvidenceEvaluator(Evaluator):
    id = "evaluator.architecture-fitness.quality.scenario-evidence.record"
    kind = "deterministic"

    def _scope(self, target, has_record):
        return target.scope(
            description=(
                "Architecture quality-attribute scenario record at the pinned "
                "revision; language-neutral JSON evidence."
            ),
            paths=[SCENARIOS_REL_PATH] if has_record else [],
            excluded=[
                "unrecorded stakeholder scenario workshops",
                "runtime quality-attribute measurements",
                "documentation and configuration files",
            ],
        )

    def _no_record_result(self, criterion, manifest, target, reproduce):
        evidence = [
            evidence_item(
                "judgment",
                SCENARIOS_REL_PATH,
                "No architecture scenario record found at the pinned revision; "
                "the criterion applies only where scenarios are declared.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, False),
        )

    def _ambiguous_result(
        self, criterion, manifest, target, reproduce, message, evidence=None
    ):
        evidence = list(evidence or []) + [
            evidence_item("judgment", SCENARIOS_REL_PATH, message, reproduce)
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="insufficient_evidence",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, True),
            ambiguous=True,
        )

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        min_per_qa = _threshold(criterion, "min_scenarios_per_quality_attribute")
        require_quant = _threshold(criterion, "require_quantified_response_measure")
        if None in (min_per_qa, require_quant):
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define "
                    "min_scenarios_per_quality_attribute and "
                    "require_quantified_response_measure; refusing hardcoded limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
            )

        _path, doc, error = _read_record(target, SCENARIOS_REL_PATH)
        if doc is None and error is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if error:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                f"Scenario record could not be interpreted: {error}; no verdict is forced.",
            )

        scenarios = doc.get("scenarios")
        if not isinstance(scenarios, list):
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                "Scenario record does not declare a scenarios list; no verdict is forced.",
            )
        if not scenarios:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                "Scenario record declares no scenarios; coverage cannot be judged.",
            )

        exceptions = _config_exceptions(config, "scenario")
        evidence = []
        violations = []
        for index, item in enumerate(scenarios):
            if not isinstance(item, dict):
                violations.append((f"scenario[{index}]", ["entry is not a JSON object"]))
                evidence.append(
                    evidence_item(
                        "context-record",
                        SCENARIOS_REL_PATH,
                        f"scenario[{index}] is not a JSON object; VIOLATION",
                        reproduce,
                    )
                )
                continue
            scenario_id = str(item.get("id") or f"scenario[{index}]")
            missing = [
                part for part in SCENARIO_REQUIRED_PARTS if not _nonempty_str(item.get(part))
            ]
            measure = item.get("response_measure")
            issues = []
            if missing:
                issues.append("missing required scenario part(s): " + ", ".join(missing))
            if (
                require_quant
                and _nonempty_str(measure)
                and not re.search(r"\d", measure)
            ):
                issues.append(
                    "response_measure has no numeric target/unit and is not quantified"
                )
            if issues:
                exception = next(
                    (rec for rec in exceptions if rec.get("scenario") == scenario_id),
                    None,
                )
                if exception:
                    evidence.append(
                        evidence_item(
                            "context-record",
                            SCENARIOS_REL_PATH,
                            f"scenario `{scenario_id}`: {'; '.join(issues)}; covered "
                            f"by approved exception `{exception.get('id')}`: "
                            f"{exception.get('justification', '')}",
                            reproduce,
                        )
                    )
                else:
                    violations.append((scenario_id, issues))
                    evidence.append(
                        evidence_item(
                            "context-record",
                            SCENARIOS_REL_PATH,
                            f"scenario `{scenario_id}`: {'; '.join(issues)}; VIOLATION",
                            reproduce,
                        )
                    )
            else:
                evidence.append(
                    evidence_item(
                        "context-record",
                        SCENARIOS_REL_PATH,
                        f"scenario `{scenario_id}` for quality attribute "
                        f"`{item.get('quality_attribute')}` has all six scenario "
                        f"parts and quantified response_measure `{measure}`",
                        reproduce,
                    )
                )

        declared = doc.get("declared_quality_attributes")
        if isinstance(declared, list) and declared:
            counts = Counter(
                str(item.get("quality_attribute"))
                for item in scenarios
                if isinstance(item, dict)
                and _nonempty_str(item.get("quality_attribute"))
            )
            for attribute in declared:
                if not _nonempty_str(attribute):
                    continue
                observed_count = counts.get(attribute, 0)
                if observed_count < int(min_per_qa):
                    violations.append(
                        (
                            f"declared_quality_attributes/{attribute}",
                            [
                                f"{observed_count} scenario(s), minimum {min_per_qa}"
                            ],
                        )
                    )
                    evidence.append(
                        evidence_item(
                            "context-record",
                            SCENARIOS_REL_PATH,
                            f"declared quality attribute `{attribute}` has "
                            f"{observed_count} scenario(s), minimum {min_per_qa}; VIOLATION",
                            reproduce,
                        )
                    )

        scope = self._scope(target, True)
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=scope,
                notes=[
                    f"{len(violations)} scenario issue(s) found without an approved exception."
                ],
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=scope,
            notes=[
                f"All {len(scenarios)} declared scenario(s) satisfy the approved scenario-evidence rule."
            ],
        )


class DependencyBoundaryEvaluator(Evaluator):
    id = "evaluator.architecture-fitness.dependencies.boundary-direction.ast"
    kind = "deterministic"

    def _scope(self, target, paths=None):
        return target.scope(
            description=(
                "In-scope hand-written Python modules matched by declared layers "
                "in architecture/boundaries.json at the pinned revision."
            ),
            paths=paths or [],
            excluded=[
                "unassigned modules outside declared layers",
                "test files and snapshots",
                "generated or vendored code",
                "non-Python source languages",
            ],
        )

    def _no_record_result(self, criterion, manifest, target, reproduce):
        evidence = [
            evidence_item(
                "judgment",
                BOUNDARIES_REL_PATH,
                "No architecture boundary record found at the pinned revision; "
                "the criterion applies only where dependency boundaries are declared.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target),
        )

    def _ambiguous_result(
        self, criterion, manifest, target, reproduce, message, evidence=None, paths=None
    ):
        evidence = list(evidence or []) + [
            evidence_item("judgment", BOUNDARIES_REL_PATH, message, reproduce)
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="insufficient_evidence",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, paths),
            ambiguous=True,
        )

    def _parse_boundaries(self, doc):
        layers_raw = doc.get("layers")
        allowed_raw = doc.get("allowed_dependencies")
        if not isinstance(layers_raw, list) or not layers_raw:
            return None, "layers list is missing or empty"
        if not isinstance(allowed_raw, dict):
            return None, "allowed_dependencies object is missing"
        layers = []
        for item in layers_raw:
            if (
                not isinstance(item, dict)
                or not _nonempty_str(item.get("id"))
                or not isinstance(item.get("paths"), list)
                or not item.get("paths")
            ):
                return None, "layer entry is missing id or paths"
            patterns = [str(p) for p in item["paths"] if _nonempty_str(p)]
            if not patterns:
                return None, f"layer `{item.get('id')}` has no path patterns"
            layers.append((str(item["id"]).strip(), patterns))
        allowed = {}
        for key, values in allowed_raw.items():
            if not isinstance(values, list):
                return None, f"allowed_dependencies for `{key}` is not a list"
            allowed[str(key)] = [str(v) for v in values]
        return {"layers": layers, "allowed": allowed}, None

    def _layer_for(self, rel_path, layers):
        for layer_id, patterns in layers:
            if any(_path_matches(rel_path, pattern) for pattern in patterns):
                return layer_id
        return None

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        max_forbidden = _threshold(
            criterion, "max_forbidden_cross_layer_imports_per_module"
        )
        if max_forbidden is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define "
                    "max_forbidden_cross_layer_imports_per_module; refusing "
                    "hardcoded limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
            )
        _path, doc, error = _read_record(target, BOUNDARIES_REL_PATH)
        if doc is None and error is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if error:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                f"Boundary record could not be interpreted: {error}; no verdict is forced.",
            )
        parsed, parse_problem = self._parse_boundaries(doc)
        if parse_problem:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                f"Boundary record is incomplete: {parse_problem}; no verdict is forced.",
            )
        if not target.python_files:
            if target.other_source_files:
                evidence = [
                    evidence_item(
                        "source-location",
                        "target",
                        "No in-scope Python source files found; the reference "
                        "boundary evaluator supports Python AST imports only.",
                        reproduce,
                    )
                ]
                return self._result(
                    criterion=criterion,
                    manifest=manifest,
                    target=target,
                    definition="unavailable",
                    evidence=evidence,
                    limitations=self._limitations(criterion, manifest),
                    scope=target.scope(
                        description="No in-scope Python source files; other source languages present.",
                        paths=[],
                        excluded=[rel for rel, _ in target.other_source_files][:50],
                    ),
                    notes=["unsupported source language for the Python reference implementation"],
                    unsupported=True,
                )
            return self._no_record_result(criterion, manifest, target, reproduce)

        layers = parsed["layers"]
        allowed = parsed["allowed"]
        assigned = {}
        for rel, _file_path in target.python_files:
            layer_id = self._layer_for(rel, layers)
            if layer_id is not None:
                assigned[rel] = layer_id
        if not assigned:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                "Declared boundary layers match no in-scope Python module; "
                "dependency fitness cannot be determined.",
            )

        module_map = {_module_key(rel): rel for rel, _ in target.python_files}
        path_by_rel = {rel: path for rel, path in target.python_files}
        exceptions = _config_exceptions(config, "from")
        evidence = []
        violations = []
        parse_errors = []
        dynamic_imports = []
        parsed_files = 0

        for rel in sorted(assigned):
            source_layer = assigned[rel]
            tree, error = parse_python(path_by_rel[rel])
            if error:
                parse_errors.append((rel, error))
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel,
                        f"Could not parse module `{rel}`: {error}",
                        reproduce,
                    )
                )
                continue
            parsed_files += 1
            resolved, dynamic = _collect_imports(tree, rel, module_map)
            for lineno, description in dynamic:
                dynamic_imports.append((rel, lineno, description))
                evidence.append(
                    evidence_item(
                        "source-location",
                        f"{rel}:{lineno}",
                        f"Dynamic import in module `{rel}` ({description}); "
                        "dependency boundary cannot be determined statically.",
                        reproduce,
                    )
                )
            allowed_edges = []
            forbidden_edges = []
            for lineno, target_rel, display in resolved:
                target_layer = assigned.get(target_rel)
                if target_layer is None or target_layer == source_layer:
                    allowed_edges.append(f"{display}@{lineno} -> {target_rel}")
                    continue
                if target_layer in allowed.get(source_layer, []):
                    allowed_edges.append(
                        f"{display}@{lineno} -> {target_rel} (layer {target_layer})"
                    )
                    continue
                exception = next(
                    (
                        rec
                        for rec in exceptions
                        if rec.get("from") in (rel, _module_key(rel))
                        and rec.get("to")
                        in (target_rel, _module_key(target_rel), target_layer)
                    ),
                    None,
                )
                edge_text = (
                    f"{display}@{lineno} -> {target_rel} "
                    f"(layer {source_layer} -> {target_layer})"
                )
                if exception:
                    allowed_edges.append(
                        f"{edge_text} [approved exception `{exception.get('id')}`]"
                    )
                else:
                    forbidden_edges.append(edge_text)
            observed = (
                f"module `{rel}` layer `{source_layer}`: "
                f"allowed_imports={allowed_edges}; forbidden_imports={forbidden_edges}"
            )
            if len(forbidden_edges) > int(max_forbidden):
                violations.append((rel, forbidden_edges))
                observed += (
                    f"; VIOLATION: {len(forbidden_edges)} forbidden dependency "
                    f"edge(s) exceed limit {max_forbidden} without approved exception"
                )
            elif forbidden_edges:
                observed += (
                    f"; within approved limit {max_forbidden} forbidden edge(s)"
                )
            else:
                observed += "; no forbidden cross-layer imports"
            evidence.append(
                evidence_item("source-structure", rel, observed, reproduce)
            )

        scope = self._scope(target, sorted(assigned))
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=scope,
                notes=[
                    f"{len(violations)} forbidden dependency edge(s) found without an approved exception."
                ],
            )
        if parse_errors or dynamic_imports:
            definition = (
                "unavailable"
                if parse_errors and parsed_files == 0
                else "insufficient_evidence"
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition=definition,
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=scope,
                notes=[
                    "Dependency boundary could not be fully determined (parse errors or dynamic imports); no compliance verdict."
                ],
                ambiguous=definition == "insufficient_evidence",
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=scope,
            notes=[
                f"All {len(assigned)} assigned module(s) respect the declared dependency boundaries."
            ],
        )


class TradeoffDecisionEvaluator(Evaluator):
    id = "evaluator.architecture-fitness.tradeoffs.decision-evidence.record"
    kind = "deterministic"

    def _scope(self, target, has_record):
        return target.scope(
            description=(
                "Architecture decision and trade-off record at the pinned "
                "revision; language-neutral JSON evidence."
            ),
            paths=[DECISIONS_REL_PATH] if has_record else [],
            excluded=[
                "undocumented design discussions",
                "runtime quality-attribute measurements",
                "documentation and configuration files",
            ],
        )

    def _no_record_result(self, criterion, manifest, target, reproduce):
        evidence = [
            evidence_item(
                "judgment",
                DECISIONS_REL_PATH,
                "No architecture decision record found at the pinned revision; "
                "the criterion applies only where decisions are declared.",
                reproduce,
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, False),
        )

    def _ambiguous_result(
        self, criterion, manifest, target, reproduce, message, evidence=None
    ):
        evidence = list(evidence or []) + [
            evidence_item("judgment", DECISIONS_REL_PATH, message, reproduce)
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="insufficient_evidence",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=self._scope(target, True),
            ambiguous=True,
        )

    def _decision_issues(self, decision, min_alternatives, min_attributes):
        issues = []
        missing = [
            field
            for field in DECISION_REQUIRED_TEXT
            if not _nonempty_str(decision.get(field))
        ]
        if missing:
            issues.append("missing required field(s): " + ", ".join(missing))
        alternatives = decision.get("alternatives")
        valid_alternatives = 0
        if isinstance(alternatives, list):
            for item in alternatives:
                if _nonempty_str(item):
                    valid_alternatives += 1
                elif isinstance(item, dict) and _nonempty_str(
                    item.get("option") or item.get("name")
                ):
                    valid_alternatives += 1
        if valid_alternatives < int(min_alternatives):
            issues.append(
                f"alternatives considered={valid_alternatives}, minimum {min_alternatives}"
            )
        quality_attributes = decision.get("quality_attributes")
        valid_attributes = 0
        if isinstance(quality_attributes, list):
            for item in quality_attributes:
                if (
                    isinstance(item, dict)
                    and _nonempty_str(item.get("attribute"))
                    and _nonempty_str(item.get("trade_off"))
                ):
                    valid_attributes += 1
        if valid_attributes < int(min_attributes):
            issues.append(
                "quality attributes with trade-off evidence="
                f"{valid_attributes}, minimum {min_attributes}"
            )
        return issues

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        min_alternatives = _threshold(criterion, "min_alternatives_considered")
        min_attributes = _threshold(criterion, "min_quality_attributes_traded_off")
        if None in (min_alternatives, min_attributes):
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define min_alternatives_considered "
                    "and min_quality_attributes_traded_off; refusing hardcoded limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
            )

        _path, doc, error = _read_record(target, DECISIONS_REL_PATH)
        if doc is None and error is None:
            return self._no_record_result(criterion, manifest, target, reproduce)
        if error:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                f"Decision record could not be interpreted: {error}; no verdict is forced.",
            )
        decisions = doc.get("decisions")
        if not isinstance(decisions, list):
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                "Decision record does not declare a decisions list; no verdict is forced.",
            )
        if not decisions:
            return self._ambiguous_result(
                criterion,
                manifest,
                target,
                reproduce,
                "Decision record declares no decisions; trade-off evidence cannot be judged.",
            )

        accepted = []
        pending = []
        ignored = []
        for index, item in enumerate(decisions):
            if not isinstance(item, dict):
                pending.append((f"decision[{index}]", None))
                continue
            status = str(item.get("status") or "").strip().lower()
            if status in ("accepted", "approved"):
                accepted.append((str(item.get("id") or f"decision[{index}]"), item))
            elif status in ("superseded", "rejected", "deprecated"):
                ignored.append(str(item.get("id") or f"decision[{index}]"))
            else:
                pending.append((str(item.get("id") or f"decision[{index}]"), item))

        if not accepted:
            if pending:
                evidence = [
                    evidence_item(
                        "context-record",
                        DECISIONS_REL_PATH,
                        f"Only non-binding decision(s) present: "
                        f"{[item_id for item_id, _item in pending]}; accepted decisions "
                        "are required before trade-off evidence can be judged.",
                        reproduce,
                    )
                ]
                return self._ambiguous_result(
                    criterion,
                    manifest,
                    target,
                    reproduce,
                    "No accepted architecture decision is available to evaluate.",
                    evidence=evidence,
                )
            evidence = [
                evidence_item(
                    "context-record",
                    DECISIONS_REL_PATH,
                    f"Decision record contains only inactive decision(s): {ignored}; "
                    "no active decision is governed by the criterion.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=self._scope(target, True),
            )

        exceptions = _config_exceptions(config, "decision")
        evidence = []
        violations = []
        for decision_id, decision in accepted:
            issues = self._decision_issues(decision, min_alternatives, min_attributes)
            if issues:
                exception = next(
                    (rec for rec in exceptions if rec.get("decision") == decision_id),
                    None,
                )
                if exception:
                    evidence.append(
                        evidence_item(
                            "context-record",
                            DECISIONS_REL_PATH,
                            f"decision `{decision_id}`: {'; '.join(issues)}; covered "
                            f"by approved exception `{exception.get('id')}`: "
                            f"{exception.get('justification', '')}",
                            reproduce,
                        )
                    )
                else:
                    violations.append((decision_id, issues))
                    evidence.append(
                        evidence_item(
                            "context-record",
                            DECISIONS_REL_PATH,
                            f"decision `{decision_id}`: {'; '.join(issues)}; VIOLATION",
                            reproduce,
                        )
                    )
            else:
                evidence.append(
                    evidence_item(
                        "context-record",
                        DECISIONS_REL_PATH,
                        f"decision `{decision_id}` records at least "
                        f"{min_alternatives} alternative(s) and "
                        f"{min_attributes} quality-attribute trade-off(s) with rationale "
                        "and consequences",
                        reproduce,
                    )
                )
        if pending:
            evidence.append(
                evidence_item(
                    "context-record",
                    DECISIONS_REL_PATH,
                    f"Non-binding decision(s) ignored for verdict: "
                    f"{[item_id for item_id, _item in pending]}",
                    reproduce,
                )
            )
        if ignored:
            evidence.append(
                evidence_item(
                    "context-record",
                    DECISIONS_REL_PATH,
                    f"Inactive decision(s) out of scope: {ignored}",
                    reproduce,
                )
            )

        scope = self._scope(target, True)
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest),
                scope=scope,
                notes=[
                    f"{len(violations)} accepted decision(s) lack required trade-off evidence without an approved exception."
                ],
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=scope,
            notes=[
                f"All {len(accepted)} accepted decision(s) record alternatives and quality-attribute trade-offs."
            ],
        )
