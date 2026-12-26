"""Deterministic reference evaluators for P1 evolvability criteria.

Three evaluators live here (Python 3 stdlib only, no network, deterministic):

  - evaluator.evolvability.behavior-preserving-change.records
      Validates declared change-scenario and behavior-check records supplied
      through evaluator_config. It never executes tests and never infers
      behavior preservation from the source tree or diff size alone; missing
      evidence yields not-evaluated.
  - evaluator.evolvability.change-propagation.coupling
      Computes direct dependents (afferent coupling) per in-scope Python
      module from the static import graph and compares each module against
      the approved project limit. Dynamic imports or partial parse failures
      prevent a compliance verdict.
  - evaluator.evolvability.domain-boundary.isolation
      Applies only when a domain boundary is declared in evaluator_config;
      checks that declared domain modules do not import infrastructure or
      outside-boundary modules except declared allowed adapters. It does not
      judge whether introducing a domain boundary is justified.
"""

import ast
import fnmatch
from pathlib import Path

from ..contract import evidence_item
from .base import Evaluator
from .common import location, parse_python, reproduce_command

# Documented proxy list of infrastructure/persistence/network module names.
# This list is project policy, not a source-derived rule.
INFRASTRUCTURE_MODULES = {
    "sqlite3",
    "requests",
    "urllib",
    "http",
    "socket",
    "smtplib",
    "ftplib",
    "sqlalchemy",
    "psycopg2",
    "pymysql",
    "redis",
    "boto3",
    "flask",
    "django",
    "fastapi",
    "aiohttp",
    "kafka",
    "grpc",
}


def _threshold(criterion, parameter):
    thresholds = (
        criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    )
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return None


def _module_key(rel_path):
    path = rel_path[:-3] if rel_path.endswith(".py") else rel_path
    parts = [part for part in path.split("/") if part]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _module_map(target):
    mapping = {}
    for rel, _path in target.python_files:
        mapping[_module_key(rel)] = rel
    return mapping


def _resolve_candidate(candidate, module_keys):
    if candidate in module_keys:
        return candidate
    return None


def _collect_imports(tree, rel_path, module_keys):
    """Return (resolved_keys, external_top_names, dynamic_calls)."""
    package_parts = [part for part in rel_path.split("/")[:-1] if part]
    resolved = []
    external = []
    dynamic = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                raw = alias.name
                target = _resolve_candidate(raw, module_keys)
                if target:
                    resolved.append(target)
                else:
                    external.append(raw.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            level = node.level or 0
            module = node.module or ""
            if level:
                base_parts = package_parts[: max(len(package_parts) - (level - 1), 0)]
                if module:
                    base_parts = base_parts + module.split(".")
            else:
                base_parts = module.split(".") if module else []
            for alias in node.names:
                if alias.name == "*":
                    candidates = [".".join(base_parts)]
                else:
                    candidates = [
                        ".".join(base_parts + [alias.name]),
                        ".".join(base_parts),
                    ]
                target = None
                for candidate in candidates:
                    target = _resolve_candidate(candidate, module_keys)
                    if target:
                        break
                if target:
                    resolved.append(target)
                elif level == 0 and module:
                    external.append(module.split(".")[0])
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "__import__":
                dynamic.append(
                    (getattr(node, "lineno", 0), "dynamic import via __import__")
                )
            elif isinstance(func, ast.Attribute) and func.attr == "import_module":
                dynamic.append(
                    (
                        getattr(node, "lineno", 0),
                        "dynamic import via import_module",
                    )
                )
    return sorted(set(resolved)), sorted(set(external)), dynamic


def _module_exception(config, rel_path, module_key):
    if not isinstance(config, dict):
        return None
    for record in config.get("exceptions", []) or []:
        if not isinstance(record, dict):
            continue
        name = record.get("module")
        if name in (rel_path, module_key):
            return record
    return None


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


def _allowed_dependency(target_key, target_rel, allowed):
    for entry in allowed or []:
        text = str(entry)
        if target_key == text or target_key.startswith(text + "."):
            return True
        if target_rel and (
            target_rel == text
            or target_rel.startswith(text.rstrip("/") + "/")
            or fnmatch.fnmatchcase(target_rel, text)
        ):
            return True
    return False


class BehaviorPreservingChangeEvaluator(Evaluator):
    id = "evaluator.evolvability.behavior-preserving-change.records"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        min_checks = _threshold(criterion, "min_behavior_checks_per_change")
        max_unverified = _threshold(criterion, "max_unverified_changed_symbols")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        if None in (min_checks, max_unverified):
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define min_behavior_checks_per_change "
                    "and max_unverified_changed_symbols; refusing hardcoded limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=limitations,
            )

        config = config if isinstance(config, dict) else {}
        scenarios = config.get("change_scenarios")
        in_scope_paths = {rel for rel, _ in target.python_files}
        if not isinstance(scenarios, list) or not scenarios:
            evidence = [
                evidence_item(
                    "context-record",
                    "context:change_scenarios",
                    "No declared change-scenario and behavior-check records supplied; "
                    "behavior preservation cannot be judged from the pinned source "
                    "tree alone and diff size is not used as a proxy.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=target.scope(
                    description="In-scope Python source files; change evidence required via evaluator_config.",
                    paths=sorted(in_scope_paths),
                ),
                notes=["required change-scenario/behavior-check context absent"],
                ambiguous=True,
            )

        exceptions = {}
        for record in config.get("exceptions", []) or []:
            if isinstance(record, dict) and record.get("id"):
                exceptions[record["id"]] = record

        evidence = []
        violations = []
        ambiguous = []
        compliant = []
        considered = 0

        for index, scenario in enumerate(scenarios):
            if (
                not isinstance(scenario, dict)
                or not scenario.get("id")
                or not isinstance(scenario.get("changed_files"), list)
                or not scenario.get("changed_files")
            ):
                ambiguous.append(f"scenario[{index}] missing id/changed_files")
                evidence.append(
                    evidence_item(
                        "context-record",
                        f"context:change_scenario[{index}]",
                        "Change scenario record is incomplete (requires id and "
                        "non-empty changed_files); cannot judge behavior preservation.",
                        reproduce,
                    )
                )
                continue
            scenario_id = str(scenario["id"])
            changed_files = [str(item) for item in scenario.get("changed_files") or []]
            changed_symbols = [
                str(item) for item in scenario.get("changed_symbols") or []
            ]
            if changed_symbols:
                changed_items = [
                    symbol
                    for symbol in changed_symbols
                    if symbol.split("::")[0] in in_scope_paths
                ]
                if not changed_items:
                    changed_items = [f for f in changed_files if f in in_scope_paths]
            else:
                changed_items = [f for f in changed_files if f in in_scope_paths]
            if not changed_items:
                evidence.append(
                    evidence_item(
                        "context-record",
                        f"context:change_scenario/{scenario_id}",
                        f"scenario `{scenario_id}` changed paths {changed_files} do "
                        "not touch in-scope Python source files; not applicable.",
                        reproduce,
                    )
                )
                continue
            considered += 1

            exception = None
            exception_id = scenario.get("exception_id") or scenario.get("exception")
            if exception_id and exception_id in exceptions:
                exception = exceptions[exception_id]
            elif isinstance(scenario.get("exception_record"), dict) and scenario[
                "exception_record"
            ].get("id"):
                exception = scenario["exception_record"]
            if exception:
                evidence.append(
                    evidence_item(
                        "context-record",
                        f"context:change_scenario/{scenario_id}",
                        f"scenario `{scenario_id}` declares an intentional behavior "
                        f"change covered by approved exception `{exception.get('id')}`: "
                        f"{exception.get('justification', '')}",
                        reproduce,
                    )
                )
                compliant.append(scenario_id)
                continue

            checks = scenario.get("checks")
            if not isinstance(checks, list):
                ambiguous.append(f"scenario `{scenario_id}` has no checks list")
                evidence.append(
                    evidence_item(
                        "test-result",
                        f"context:change_scenario/{scenario_id}/checks",
                        f"scenario `{scenario_id}` has no behavior-check list; "
                        "cannot determine behavior preservation.",
                        reproduce,
                    )
                )
                continue
            if len(checks) < min_checks:
                evidence.append(
                    evidence_item(
                        "test-result",
                        f"context:change_scenario/{scenario_id}/checks",
                        f"scenario `{scenario_id}` supplies {len(checks)} behavior "
                        f"check(s), fewer than required {min_checks}.",
                        reproduce,
                    )
                )
                violations.append(scenario_id)
                continue

            covers = set()
            scenario_violation = False
            scenario_ambiguous = False
            for check_index, check in enumerate(checks):
                if (
                    not isinstance(check, dict)
                    or not check.get("id")
                    or "status" not in check
                ):
                    scenario_ambiguous = True
                    evidence.append(
                        evidence_item(
                            "test-result",
                            f"context:change_scenario/{scenario_id}/check[{check_index}]",
                            "Behavior-check record is incomplete (requires id and status).",
                            reproduce,
                        )
                    )
                    continue
                check_id = str(check.get("id"))
                status = str(check.get("status"))
                check_covers = check.get("covers")
                if not isinstance(check_covers, list):
                    check_covers = []
                observed = (
                    f"scenario `{scenario_id}` check `{check_id}` "
                    f"kind={check.get('kind', 'unspecified')} status={status} "
                    f"covers={sorted(str(x) for x in check_covers)}"
                )
                if status == "passed":
                    covers.update(str(item) for item in check_covers)
                    evidence.append(
                        evidence_item(
                            "test-result",
                            f"context:change_scenario/{scenario_id}/check/{check_id}",
                            observed,
                            reproduce,
                        )
                    )
                elif status in ("failed", "error"):
                    evidence.append(
                        evidence_item(
                            "test-result",
                            f"context:change_scenario/{scenario_id}/check/{check_id}",
                            observed + "; failing behavior-preservation check",
                            reproduce,
                        )
                    )
                    scenario_violation = True
                else:
                    evidence.append(
                        evidence_item(
                            "test-result",
                            f"context:change_scenario/{scenario_id}/check/{check_id}",
                            observed + "; check did not establish behavior preservation",
                            reproduce,
                        )
                    )
                    scenario_ambiguous = True

            def _is_covered(item):
                if item in covers:
                    return True
                if "::" in item and item.split("::")[0] in covers:
                    return True
                return False

            unverified = [item for item in changed_items if not _is_covered(item)]
            if unverified:
                evidence.append(
                    evidence_item(
                        "metric",
                        f"context:change_scenario/{scenario_id}/coverage",
                        f"scenario `{scenario_id}` unverified changed scope "
                        f"{sorted(unverified)} (max_unverified_changed_symbols<="
                        f"{max_unverified}); passing check coverage={sorted(covers)}",
                        reproduce,
                    )
                )
            if scenario_violation:
                violations.append(scenario_id)
            elif scenario_ambiguous:
                ambiguous.append(scenario_id)
            elif len(unverified) > max_unverified:
                violations.append(scenario_id)
            else:
                compliant.append(scenario_id)

        scope = target.scope(
            description=(
                "In-scope hand-written Python source files at the pinned revision "
                "with declared change-scenario and behavior-check records supplied "
                "through evaluator_config."
            ),
            paths=sorted(in_scope_paths),
        )
        if considered == 0:
            evidence.append(
                evidence_item(
                    "context-record",
                    "context:change_scenarios",
                    "No declared change scenario touches in-scope Python source files.",
                    reproduce,
                )
            )
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
            )
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(violations)} of {considered} in-scope change scenario(s) "
                    "lack passing behavior-preservation evidence or show a failing check."
                ],
            )
        if ambiguous:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(ambiguous)} of {considered} in-scope change scenario(s) "
                    "could not be decided from the supplied evidence."
                ],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            scope=scope,
            notes=[
                f"All {len(compliant)} in-scope change scenario(s) carry passing "
                "behavior-preservation evidence covering their declared changed scope."
            ],
        )


class ChangePropagationCouplingEvaluator(Evaluator):
    id = "evaluator.evolvability.change-propagation.coupling"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        limit = _threshold(criterion, "max_direct_dependents_per_module")
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        if limit is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define max_direct_dependents_per_module; "
                    "refusing hardcoded limits.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=limitations,
            )

        module_keys = _module_map(target)
        dependents = {key: set() for key in module_keys}
        evidence = []
        parse_errors = []
        dynamic_imports = []
        parsed_files = 0

        for rel_path, path in target.python_files:
            tree, error = parse_python(path)
            if error:
                parse_errors.append((rel_path, error))
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        f"Could not parse in-scope file: {error}",
                        reproduce,
                    )
                )
                continue
            parsed_files += 1
            resolved, external, dynamic = _collect_imports(
                tree, rel_path, module_keys
            )
            for lineno, description in dynamic:
                dynamic_imports.append((rel_path, lineno, description))
                evidence.append(
                    evidence_item(
                        "source-location",
                        f"{rel_path}:{lineno}",
                        f"Dynamic import detected ({description}); static dependency "
                        "graph is incomplete.",
                        reproduce,
                    )
                )
            source_key = _module_key(rel_path)
            for target_key in resolved:
                if target_key != source_key:
                    dependents.setdefault(target_key, set()).add(source_key)
            evidence.append(
                evidence_item(
                    "source-structure",
                    rel_path,
                    f"module `{source_key}` resolved in-scope imports="
                    f"{resolved}; external modules={external}",
                    reproduce,
                )
            )

        if parsed_files == 0:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=limitations,
                notes=["No in-scope Python file could be parsed."],
            )

        violations = []
        for key in sorted(dependents):
            rel_path = module_keys[key]
            direct = sorted(dependents[key])
            count = len(direct)
            observed = (
                f"module `{key}` ({rel_path}): direct_dependents={count} "
                f"(limit<={limit}); dependents={direct}"
            )
            if count > limit:
                exception = _module_exception(config, rel_path, key)
                if exception:
                    observed += (
                        f"; exceeds limit but covered by approved exception "
                        f"`{exception.get('id')}`: {exception.get('justification', '')}"
                    )
                    evidence.append(
                        evidence_item("metric", rel_path, observed, reproduce)
                    )
                else:
                    observed += f"; EXCEEDS LIMIT: {count} > {limit}"
                    evidence.append(
                        evidence_item("metric", rel_path, observed, reproduce)
                    )
                    violations.append((rel_path, key, count))
            else:
                observed += "; within limit"
                evidence.append(evidence_item("metric", rel_path, observed, reproduce))

        scope = target.scope(
            description=(
                "In-scope hand-written Python modules at the pinned revision; "
                "direct dependents are other in-scope modules whose static import "
                "statements resolve to the module."
            ),
            paths=sorted(rel for rel, _ in target.python_files),
        )
        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(violations)} of {len(dependents)} module(s) exceed the "
                    f"approved direct-dependent limit {limit} without an approved exception."
                ],
            )
        if parse_errors or dynamic_imports:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    "Dependency graph is incomplete (parse errors or dynamic imports); "
                    "no compliance verdict is claimed."
                ],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            scope=scope,
            notes=[
                f"All {len(dependents)} in-scope module(s) are within the approved "
                f"direct-dependent limit {limit}."
            ],
        )


class DomainBoundaryIsolationEvaluator(Evaluator):
    id = "evaluator.evolvability.domain-boundary.isolation"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        limit = _threshold(
            criterion, "max_direct_infrastructure_imports_per_domain_module"
        )
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        if limit is None:
            evidence = [
                evidence_item(
                    "source-location",
                    "criterion",
                    "Approved criterion does not define "
                    "max_direct_infrastructure_imports_per_domain_module; refusing "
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
                limitations=limitations,
            )

        config = config if isinstance(config, dict) else {}
        boundaries = config.get("domain_boundaries")
        in_scope_paths = sorted(rel for rel, _ in target.python_files)
        scope = target.scope(
            description=(
                "In-scope hand-written Python source files at the pinned revision "
                "checked against declared domain boundary declarations in evaluator_config."
            ),
            paths=in_scope_paths,
        )
        if not isinstance(boundaries, list) or not boundaries:
            if config.get("domain_complexity_record"):
                evidence = [
                    evidence_item(
                        "context-record",
                        "context:domain_boundaries",
                        "A domain-complexity record was supplied but no domain boundary "
                        "declaration was provided; boundary isolation cannot be judged.",
                        reproduce,
                    )
                ]
                return self._result(
                    criterion=criterion,
                    manifest=manifest,
                    target=target,
                    definition="insufficient_evidence",
                    evidence=evidence,
                    limitations=limitations,
                    scope=scope,
                    notes=["domain complexity declared without boundary evidence"],
                    ambiguous=True,
                )
            evidence = [
                evidence_item(
                    "context-record",
                    "context:domain_boundaries",
                    "No domain boundary or bounded context is declared in "
                    "evaluator_config; the criterion applies only where a boundary is "
                    "declared and does not infer that adding abstraction is justified.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
            )

        module_keys = _module_map(target)
        path_by_rel = {rel: path for rel, path in target.python_files}
        boundary_reports = []
        unresolved = []
        for boundary in boundaries:
            if not isinstance(boundary, dict):
                unresolved.append("malformed boundary declaration")
                continue
            boundary_id = str(boundary.get("id") or "boundary")
            patterns = boundary.get("paths") or []
            matched = [
                rel
                for rel in in_scope_paths
                if any(_path_matches(rel, pattern) for pattern in patterns)
            ]
            if not matched:
                unresolved.append(boundary_id)
            boundary_reports.append((boundary_id, boundary, matched))

        if not any(matched for _bid, _boundary, matched in boundary_reports):
            evidence = [
                evidence_item(
                    "context-record",
                    f"context:domain_boundaries/{boundary_id}",
                    f"Declared domain boundary `{boundary_id}` matched no in-scope "
                    "Python modules; boundary evidence cannot be determined.",
                    reproduce,
                )
                for boundary_id in unresolved
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=["declared domain boundaries matched no in-scope modules"],
                ambiguous=True,
            )

        evidence = []
        violations = []
        parse_errors = []
        dynamic_imports = []
        for boundary_id, boundary, matched in boundary_reports:
            if not matched:
                evidence.append(
                    evidence_item(
                        "context-record",
                        f"context:domain_boundaries/{boundary_id}",
                        f"Declared domain boundary `{boundary_id}` matched no in-scope "
                        "Python modules; boundary evidence is incomplete.",
                        reproduce,
                    )
                )
                continue
            allowed = boundary.get("allowed_dependencies") or []
            domain_keys = {_module_key(rel) for rel in matched}
            for rel in sorted(matched):
                tree, error = parse_python(path_by_rel[rel])
                if error:
                    parse_errors.append((rel, error))
                    evidence.append(
                        evidence_item(
                            "source-location",
                            rel,
                            f"Could not parse domain module: {error}",
                            reproduce,
                        )
                    )
                    continue
                resolved, external, dynamic = _collect_imports(
                    tree, rel, module_keys
                )
                for lineno, description in dynamic:
                    dynamic_imports.append((rel, lineno, description))
                    evidence.append(
                        evidence_item(
                            "source-location",
                            f"{rel}:{lineno}",
                            f"Dynamic import detected in domain module "
                            f"({description}); boundary isolation cannot be determined.",
                            reproduce,
                        )
                    )
                outside = []
                infrastructure = []
                allowed_hits = []
                for target_key in resolved:
                    if target_key in domain_keys:
                        continue
                    target_rel = module_keys.get(target_key)
                    if _allowed_dependency(target_key, target_rel, allowed):
                        allowed_hits.append(f"{target_key} ({target_rel})")
                    else:
                        outside.append(f"{target_key} ({target_rel})")
                for external_name in external:
                    if external_name in INFRASTRUCTURE_MODULES:
                        if _allowed_dependency(external_name, None, allowed):
                            allowed_hits.append(external_name)
                        else:
                            infrastructure.append(external_name)
                observed = (
                    f"domain boundary `{boundary_id}` module `{_module_key(rel)}` "
                    f"({rel}): outside_boundary_imports={sorted(outside)}; "
                    f"infrastructure_imports={sorted(infrastructure)}; "
                    f"allowed_adapter_imports={sorted(allowed_hits)}"
                )
                count = len(outside) + len(infrastructure)
                if count > limit:
                    exception = _module_exception(config, rel, _module_key(rel))
                    if exception:
                        observed += (
                            f"; exceeds limit but covered by approved exception "
                            f"`{exception.get('id')}`: {exception.get('justification', '')}"
                        )
                        evidence.append(
                            evidence_item("source-structure", rel, observed, reproduce)
                        )
                    else:
                        observed += (
                            f"; EXCEEDS LIMIT: {count} > {limit} direct "
                            "infrastructure/outside-boundary import(s)"
                        )
                        evidence.append(
                            evidence_item("source-structure", rel, observed, reproduce)
                        )
                        violations.append((rel, boundary_id, count))
                else:
                    observed += "; within limit"
                    evidence.append(
                        evidence_item("source-structure", rel, observed, reproduce)
                    )

        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{len(violations)} declared domain module(s) import infrastructure "
                    f"or outside-boundary modules beyond limit {limit} without an "
                    "approved exception or allowed adapter."
                ],
            )
        if parse_errors or dynamic_imports or unresolved:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    "Boundary isolation could not be fully determined (unresolved "
                    "boundary, parse errors, or dynamic imports); no compliance verdict."
                ],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            scope=scope,
            notes=[
                "All declared domain modules stay within the approved direct "
                "infrastructure/outside-boundary import limit."
            ],
        )
