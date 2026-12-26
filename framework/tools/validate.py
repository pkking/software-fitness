#!/usr/bin/env python3
"""Stdlib structural validator for framework schemas and artifacts.

Checks:
  - every JSON file under framework/ parses;
  - every artifact validates against its schema using a small JSON Schema
    draft 2020-12 subset validator (type, required, properties,
    additionalProperties, enum, const, pattern, items, minItems/maxItems,
    minimum/maximum, local $ref);
  - criterion-specific rules (citation shape, context-required consistency,
    no quote field anywhere);
  - evaluator-manifest rules (path/id/version shape, criterion existence and
    approved status, criterion content hash match, five unique outcomes,
    mandatory limitations, context-required cannot_evaluate_when);
  - the canonical content-hash chain via content_hash.check().

No third-party dependencies. Exit 0 on success, 1 on any error.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCHEMAS = ROOT / "schemas"

sys.path.insert(0, str(HERE))
import content_hash  # noqa: E402

KIND_TO_SCHEMA = {
    "criterion": "criterion.schema.json",
    "evaluator-manifest": "evaluator-manifest.schema.json",
    "evaluation-run": "evaluation-run.schema.json",
    "baseline-manifest": "baseline-manifest.schema.json",
    "approval-record": "approval-record.schema.json",
    "protection-policy": "protection-policy.schema.json",
    "validation-case-set": "validation-case-set.schema.json",
    "validation-config": "validation-config.schema.json",
    "validation-report": "validation-report.schema.json",
    "verification-report": "verification-report.schema.json",
    "heldout-manifest": "heldout-manifest.schema.json",
    "portability-report": "portability-report.schema.json",
    "adaptation-record": "adaptation-record.schema.json",
    "six-dimension-assessment": "six-dimension-assessment.schema.json",
}


def resolve_ref(root_schema, ref):
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node = root_schema
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[part]
    return node


def type_ok(value, expected):
    if isinstance(expected, list):
        return any(type_ok(value, t) for t in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    raise ValueError(f"unknown schema type: {expected}")


def validate_node(value, schema, root_schema, path, errors):
    if "$ref" in schema:
        return validate_node(
            value, resolve_ref(root_schema, schema["$ref"]), root_schema, path, errors
        )
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum {schema['enum']}")
    if "type" in schema and not type_ok(value, schema["type"]):
        errors.append(f"{path}: expected type {schema['type']}, got {type(value).__name__}")
        return
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: does not match pattern {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        for key, sub in value.items():
            if key in props:
                validate_node(sub, props[key], root_schema, f"{path}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {key!r}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems {schema['maxItems']}")
        if "items" in schema:
            for i, item in enumerate(value):
                validate_node(item, schema["items"], root_schema, f"{path}[{i}]", errors)


def find_key(node, key, path=""):
    hits = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                hits.append(f"{path}.{k}" if path else k)
            hits.extend(find_key(v, key, f"{path}.{k}" if path else k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            hits.extend(find_key(v, key, f"{path}[{i}]"))
    return hits


def _load_json_files(errors):
    parsed = {}
    for path in sorted(ROOT.rglob("*.json")):
        if "fixtures" in path.relative_to(ROOT).parts:
            # Evaluator fixture trees are target inputs, not framework artifacts.
            continue
        try:
            parsed[path] = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path.relative_to(ROOT)}: JSON parse error: {exc}")
    return parsed


def _load_schemas():
    schemas = {}
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        schemas[path.name] = json.loads(path.read_text(encoding="utf-8"))
    return schemas


def _load_criterion(rel, crit_ref, errors):
    crit_path = (
        ROOT
        / "criteria"
        / str(crit_ref.get("ref"))
        / f"{crit_ref.get('version')}.json"
    )
    if not crit_path.is_file():
        errors.append(
            f"{rel}: criterion artifact {crit_ref.get('ref')}@{crit_ref.get('version')} not found"
        )
        return None, None
    return crit_path, json.loads(crit_path.read_text(encoding="utf-8"))


CITATION_PATTERNS = (
    r'^Clean Code \(1st ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Software Engineering at Google \(1st ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^How Google Tests Software \(1st ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Refactoring \(2nd ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Domain-Driven Design \(1st ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Systems Performance \(2nd ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Computer Systems: A Programmer\'s Perspective \(3rd ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
    r'^Don\'t Make Me Think, Revisited \(3rd ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", (?:p\. \d+|page unverified)$',
    r'^The Design of Everyday Things \(Revised and Expanded ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", (?:p\. \d+|page unverified)$',
    r'^Software Architecture in Practice \(4th ed\.\), Ch\. \d+ "[^"]+" / "[^"]+"(?:, p\. \d+)?$',
    r'^Designing Data-Intensive Applications \(2nd ed\.\), Ch\. \d+ "[^"]+" / "[^"]+"(?:, p\. \d+)?$',
)


def _check_citation(rel, doc, errors):
    source_ref = doc.get("source_ref", "")
    if not any(re.match(pattern, source_ref) for pattern in CITATION_PATTERNS):
        errors.append(
            f"{rel}: source_ref does not follow the #17 authorized citation convention"
        )


def _context_text_problems(op):
    problems = []
    if not op.get("why_not_operationalizable"):
        problems.append("must explain why_not_operationalizable")
    if not op.get("required_context"):
        problems.append("must list required_context")
    return problems


def _context_required_problems(op):
    problems = []
    if op.get("reliably_operationalizable") is not False:
        problems.append("must set reliably_operationalizable=false")
    return problems + _context_text_problems(op)


def _check_context_required(rel, doc, errors):
    operationalization = doc.get("operationalization", {})
    if operationalization.get("hint") != "context-required":
        return
    for problem in _context_required_problems(operationalization):
        errors.append(f"{rel}: context-required criterion {problem}")


def _check_threshold_change_control(rel, doc, errors):
    thresholds = doc.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    for index, threshold in enumerate(thresholds):
        if threshold.get("change_control") != "approval-required":
            errors.append(
                f"{rel}: threshold[{index}] change_control must be approval-required"
            )


def _run_checks(checks, *args):
    for check in checks:
        check(*args)


def _check_criterion_rules(rel, _path, doc, errors):
    _run_checks(
        (_check_citation, _check_context_required, _check_threshold_change_control),
        rel,
        doc,
        errors,
    )


def _check_evaluator_path(rel, path, doc, errors):
    try:
        parts = path.relative_to(ROOT / "evaluators").parts
    except ValueError:
        parts = ()
    if (
        len(parts) != 2
        or parts[0] != doc.get("id")
        or parts[1] != f"{doc.get('version')}.json"
    ):
        errors.append(
            f"{rel}: evaluator manifest path must be evaluators/<id>/<version>.json matching id/version"
        )


def _check_evaluator_criterion_ref(rel, crit_ref, crit_doc, crit_path, errors):
    if (
        crit_doc.get("id") != crit_ref.get("ref")
        or crit_doc.get("version") != crit_ref.get("version")
    ):
        errors.append(
            f"{rel}: criterion ref/version mismatch with {crit_path.relative_to(ROOT)}"
        )


def _check_evaluator_criterion_status(rel, crit_ref, crit_doc, errors):
    if crit_doc.get("status") != "approved":
        errors.append(
            f"{rel}: referenced criterion status is {crit_doc.get('status')!r}, expected approved"
        )
    if crit_doc.get("content_hash") != crit_ref.get("content_hash"):
        errors.append(f"{rel}: criterion content_hash does not match referenced artifact")


def _check_evaluator_context_limitation(rel, crit_doc, doc, errors):
    operationalization = crit_doc.get("operationalization", {})
    if operationalization.get("reliably_operationalizable") is not False:
        return
    limitations = doc.get("outputs", {}).get("limitations", {})
    if not limitations.get("cannot_evaluate_when"):
        errors.append(
            f"{rel}: context-required criterion evaluator must list cannot_evaluate_when"
        )


def _check_evaluator_criterion(rel, _path, doc, errors):
    crit_ref = doc.get("criterion", {})
    crit_path, crit_doc = _load_criterion(rel, crit_ref, errors)
    if crit_doc is None:
        return
    _check_evaluator_criterion_ref(rel, crit_ref, crit_doc, crit_path, errors)
    _check_evaluator_criterion_status(rel, crit_ref, crit_doc, errors)
    _check_evaluator_context_limitation(rel, crit_doc, doc, errors)


def _check_evaluator_outputs(rel, _path, doc, errors):
    outputs = doc.get("outputs", {})
    outcomes = outputs.get("outcome_enum", [])
    expected_outcomes = [
        "passed",
        "failed",
        "not-applicable",
        "not-evaluated",
        "unavailable",
    ]
    if sorted(outcomes) != sorted(expected_outcomes) or len(set(outcomes)) != 5:
        errors.append(f"{rel}: outputs.outcome_enum must be the five unique outcomes")
    if outputs.get("limitations", {}).get("must_report") is not True:
        errors.append(f"{rel}: outputs.limitations.must_report must be true")


def _check_evaluator_manifest_rules(rel, path, doc, errors):
    _run_checks(
        (_check_evaluator_path, _check_evaluator_criterion, _check_evaluator_outputs),
        rel,
        path,
        doc,
        errors,
    )


def _check_case_set_criterion_status(rel, crit_doc, errors):
    if crit_doc.get("status") != "approved":
        errors.append(f"{rel}: referenced criterion must be approved")


def _check_case_set_criterion_hash(rel, crit_ref, crit_doc, errors):
    if crit_doc.get("content_hash") != crit_ref.get("content_hash"):
        errors.append(f"{rel}: criterion content_hash does not match referenced artifact")


def _check_case_set_criterion(rel, doc, errors):
    crit_ref = doc.get("criterion", {})
    _crit_path, crit_doc = _load_criterion(rel, crit_ref, errors)
    if crit_doc is None:
        return
    _check_case_set_criterion_status(rel, crit_doc, errors)
    _check_case_set_criterion_hash(rel, crit_ref, crit_doc, errors)


def _check_case_ids(rel, cases, errors):
    ids = [case.get("id") for case in cases]
    if len(ids) != len(set(ids)):
        errors.append(f"{rel}: duplicate case ids")


def _check_case_categories(rel, cases, errors):
    categories = {case.get("category") for case in cases}
    missing = {"compliant", "violating", "ambiguous", "out-of-scope"} - categories
    if missing:
        errors.append(f"{rel}: missing required case categories {sorted(missing)}")


def _check_case_expectations(rel, cases, errors):
    mapping = {
        "compliance": "passed",
        "violation": "failed",
        "non_applicability": "not-applicable",
        "insufficient_evidence": "not-evaluated",
        "unsupported": "not-evaluated",
        "unavailable": "unavailable",
    }
    for case in cases:
        expected_definition = case.get("expected_definition")
        expected_outcome = case.get("expected_outcome")
        mapped = mapping.get(expected_definition)
        if mapped is not None and mapped != expected_outcome:
            errors.append(
                f"{rel}: case {case.get('id')} expected_outcome {expected_outcome!r} "
                f"does not match expected_definition {expected_definition!r}"
            )


def _check_case_set_cases(rel, doc, errors):
    cases = doc.get("cases", [])
    _run_checks(
        (_check_case_ids, _check_case_categories, _check_case_expectations),
        rel,
        cases,
        errors,
    )


def _check_case_set_rules(rel, _path, doc, errors):
    _run_checks((_check_case_set_criterion, _check_case_set_cases), rel, doc, errors)


def _require_field(rel, container, key, expected, message, errors):
    if container.get(key) != expected:
        errors.append(f"{rel}: {message}")


def _check_config_change_control(rel, doc, errors):
    _require_field(
        rel,
        doc.get("thresholds", {}),
        "change_control",
        "approval-required",
        "thresholds.change_control must be approval-required",
        errors,
    )


def _check_config_heldout_policy(rel, doc, errors):
    _require_field(
        rel,
        doc.get("splits", {}).get("heldout", {}),
        "on_hash_mismatch",
        "unavailable",
        "heldout on_hash_mismatch must be unavailable",
        errors,
    )
    _require_field(
        rel,
        doc.get("protection", {}),
        "on_missing_or_hash_mismatch",
        "unavailable",
        "protection on_missing_or_hash_mismatch must be unavailable",
        errors,
    )


THRESHOLD_KEYS = (
    "min_agreement",
    "max_false_negatives",
    "max_false_positives",
    "max_unexpected_unknown_outcomes",
    "max_ambiguous_forced_verdicts",
    "max_out_of_scope_forced_verdicts",
    "min_repeatability",
)


def _missing_threshold_keys(thresholds, split):
    present = thresholds.get(split, {})
    return [key for key in THRESHOLD_KEYS if key not in present]


def _check_threshold_keys(rel, doc, errors):
    thresholds = doc.get("thresholds", {})
    for split in ("public", "heldout", "overall"):
        for key in _missing_threshold_keys(thresholds, split):
            errors.append(f"{rel}: thresholds.{split} missing {key}")


def _check_validation_config_rules(rel, _path, doc, errors):
    _run_checks(
        (_check_config_change_control, _check_config_heldout_policy, _check_threshold_keys),
        rel,
        doc,
        errors,
    )


def _check_validation_report_rules(rel, _path, doc, errors):
    _require_field(
        rel,
        doc.get("threshold_results", {}),
        "change_control",
        "approval-required",
        "threshold_results.change_control must be approval-required",
        errors,
    )


PORTABILITY_ERROR_CATEGORIES = {
    "scope": "SCOPE_ERROR",
    "missing-evidence": "MISSING_EVIDENCE",
    "access-denied": "ACCESS_DENIED",
    "execution-failure": "EXECUTION_FAILURE",
}


def _check_portability_comparability(rel, doc, errors):
    comparability = doc.get("comparability", {})
    if comparability.get("comparable") is not True:
        errors.append(f"{rel}: portability comparability.comparable must be true")
    checks = comparability.get("checks") or []
    if not checks or not all(check.get("passed") is True for check in checks):
        errors.append(f"{rel}: every portability comparability check must pass")


def _check_portability_error_cases(rel, doc, errors):
    cases = doc.get("error_cases") or []
    seen = {}
    for case in cases:
        category = case.get("category")
        seen[category] = case
        if case.get("code") != PORTABILITY_ERROR_CATEGORIES.get(category):
            errors.append(
                f"{rel}: error case {case.get('id')} code does not match category {category!r}"
            )
        if case.get("nonzero_exit") is not True or case.get("observed_exit_code", 0) <= 0:
            errors.append(
                f"{rel}: error case {case.get('id')} must demonstrate a non-zero exit code"
            )
        if case.get("structured_json") is not True:
            errors.append(
                f"{rel}: error case {case.get('id')} must demonstrate a structured JSON payload"
            )
        payload = case.get("error_payload") or {}
        if payload.get("ok") is not False:
            errors.append(
                f"{rel}: error case {case.get('id')} payload must set ok=false"
            )
        if (payload.get("error") or {}).get("code") != case.get("code"):
            errors.append(
                f"{rel}: error case {case.get('id')} payload code mismatch"
            )
    missing = sorted(set(PORTABILITY_ERROR_CATEGORIES) - set(seen))
    if missing:
        errors.append(f"{rel}: missing required portability error cases {missing}")


def _check_portability_callers(rel, doc, errors):
    callers = doc.get("callers") or []
    kinds = {caller.get("kind") for caller in callers}
    if "developer-workflow" not in kinds:
        errors.append(f"{rel}: missing developer-workflow caller")
    if not (kinds & {"external-agent", "external-ci"}):
        errors.append(f"{rel}: missing external agent/CI caller")


def _check_portability_report_rules(rel, _path, doc, errors):
    _run_checks(
        (
            _check_portability_comparability,
            _check_portability_error_cases,
            _check_portability_callers,
        ),
        rel,
        doc,
        errors,
    )


KIND_RULE_CHECKS = {
    "criterion": _check_criterion_rules,
    "evaluator-manifest": _check_evaluator_manifest_rules,
    "validation-case-set": _check_case_set_rules,
    "validation-config": _check_validation_config_rules,
    "validation-report": _check_validation_report_rules,
    "portability-report": _check_portability_report_rules,
}


def _check_kind_rules(rel, path, doc, kind, errors):
    checker = KIND_RULE_CHECKS.get(kind)
    if checker is not None:
        checker(rel, path, doc, errors)


def _check_quote_fields(rel, doc, errors):
    quote_hits = find_key(doc, "quote")
    if quote_hits:
        errors.append(f"{rel}: forbidden quote field at {quote_hits}")


def _resolve_schema_name(rel, doc, schemas, errors):
    kind = doc.get("kind") if isinstance(doc, dict) else None
    schema_name = KIND_TO_SCHEMA.get(kind)
    if schema_name is None:
        errors.append(f"{rel}: unknown or missing kind {kind!r}")
        return kind, None
    if schema_name not in schemas:
        errors.append(f"{rel}: missing schema {schema_name}")
        return kind, None
    return kind, schema_name


def _check_artifact(path, doc, schemas, errors):
    if path.parent == SCHEMAS:
        return False
    rel_parts = path.relative_to(ROOT).parts
    if "fixtures" in rel_parts:
        return False
    rel = path.relative_to(ROOT)
    kind, schema_name = _resolve_schema_name(rel, doc, schemas, errors)
    if schema_name is None:
        return False
    validate_node(doc, schemas[schema_name], schemas[schema_name], str(rel), errors)
    _check_quote_fields(rel, doc, errors)
    _check_kind_rules(rel, path, doc, kind, errors)
    return True


def _check_all_artifacts(parsed, schemas, errors):
    ok_lines = []
    for path, doc in parsed.items():
        if _check_artifact(path, doc, schemas, errors):
            ok_lines.append(
                f"[OK] schema {path.relative_to(ROOT)} ({doc.get('kind')})"
            )
    return ok_lines


def _emit(text):
    print(text)


def _emit_lines(lines):
    print(*lines, sep="\n")


def _error_report(errors):
    details = [f"  - {error}" for error in errors]
    return (
        ["\nValidation errors:"]
        + details
        + [f"\nFAILED with {len(errors)} error(s)"]
    )


def _report(errors):
    if errors:
        return _error_report(errors), 1
    return ["\nAll framework JSON artifacts valid; hash chain consistent."], 0


def main():
    errors = []
    parsed = _load_json_files(errors)
    _emit(f"parsed {len(parsed)} JSON files under framework/")
    schemas = _load_schemas()
    _emit(f"loaded {len(schemas)} schemas")
    _emit_lines(_check_all_artifacts(parsed, schemas, errors))
    _emit("\nHash chain check:")
    if content_hash.check() != 0:
        errors.append("content hash chain broken")
    lines, exit_code = _report(errors)
    _emit_lines(lines)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
